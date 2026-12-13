from collections.abc import Callable
import ctypes
from ctypes import wintypes

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QThread,
    QTimer,
)
from PySide6.QtGui import QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .audio import play_async, sfx_bank
from .drone_skin import ReconDroneSkin
from .operator_skin import OperatorSkin
from .pet_skin import CyberPetSkin
from .skin_base import BaseSkin, NetworkStatus, TelemetryState
from .telemetry_worker import TelemetryWorker

# --- Native Win32 Constants for AAA Gaming Click-Through & Global Hotkey ---
user32 = ctypes.WinDLL("user32", use_last_error=True)
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
MOD_CONTROL = 0x0002
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 101


class HudWindow(QWidget):
    """Master Win32 HUD Host Window supporting pluggable skins, click-through, and hotkeys."""

    EXPANDED_EXTRA = 435  # Extra width added when expanded (fits iGPU + dGPU readout)
    HEIGHT = 136
    MARGIN = 22

    def __init__(
        self,
        initial_skin: BaseSkin | None = None,
        on_open_gui: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._on_open_gui = on_open_gui

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        # Active Plug-in Skin
        self._skin: BaseSkin = initial_skin or OperatorSkin()

        # Telemetry & Alert State
        self._click_through = False
        self._is_hovered = False
        self._alert_expanded = False
        self._telemetry = TelemetryState()
        self._prev_mode: str = "NOMINAL"
        self._prev_net: NetworkStatus = NetworkStatus.CONNECTED

        # Geometry & Corner Snapping
        full_w = self._current_skin_width(expanded=False)
        self.resize(full_w, self.HEIGHT)
        self._snap_corner(expanded=False)

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            screen.availableGeometryChanged.connect(
                lambda _: self._snap_corner(self._should_expand())
            )

        self._anim = QPropertyAnimation(self, b"geometry")
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # Auto-collapse timer after an alert triggers temporary expansion
        self._alert_timer = QTimer(self)
        self._alert_timer.setSingleShot(True)
        self._alert_timer.timeout.connect(self._end_alert_expand)

        # 60 FPS Render Loop Timer (Purely visual drawing, zero blocking DLL calls)
        self._render_timer = QTimer(self)
        self._render_timer.timeout.connect(self._tick_animation)
        self._render_timer.start(16)

        # --- Background Syspulse Telemetry Thread Setup ---
        self._telemetry_thread = QThread(self)
        self._telemetry_worker = TelemetryWorker()
        self._telemetry_worker.moveToThread(self._telemetry_thread)

        self._telemetry_thread.started.connect(self._telemetry_worker.run)
        self._telemetry_worker.data_ready.connect(self._handle_new_telemetry)

        self._telemetry_thread.start()

        self._register_hotkey()

    def _should_expand(self) -> bool:
        return self._is_hovered or self._click_through or self._alert_expanded

    def _current_skin_width(self, expanded: bool) -> int:
        base_w = getattr(
            self._skin,
            "PET_W",
            getattr(self._skin, "DRONE_W", getattr(self._skin, "OPERATOR_W", 160)),
        )
        return base_w + self.EXPANDED_EXTRA if expanded else base_w

    def _corner_rect(self, expanded: bool) -> QRect:
        screen = QGuiApplication.primaryScreen().availableGeometry()
        width = self._current_skin_width(expanded)
        safe_w = min(width, max(160, screen.width() - self.MARGIN * 2))
        x = screen.right() - safe_w - self.MARGIN + 1
        y = (
            screen.top() + self.MARGIN
            if self._click_through
            else screen.bottom() - self.HEIGHT - self.MARGIN + 1
        )
        return QRect(x, y, safe_w, self.HEIGHT)

    def _snap_corner(self, expanded: bool) -> None:
        self.setGeometry(self._corner_rect(expanded))

    def _animate_width(self, expanded: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(self._corner_rect(expanded))
        self._anim.start()

    def _end_alert_expand(self) -> None:
        self._alert_expanded = False
        if not self._should_expand():
            self._animate_width(expanded=False)

    def set_skin(self, new_skin: BaseSkin) -> None:
        self._skin = new_skin
        self._snap_corner(self._should_expand())
        self.update()

    def _register_hotkey(self) -> None:
        user32.RegisterHotKey(
            int(self.winId()),
            HOTKEY_ID,
            MOD_CONTROL | MOD_ALT | MOD_NOREPEAT,
            ord("P"),
        )

    def set_click_through(self, enabled: bool) -> None:
        self._click_through = enabled
        hwnd = int(self.winId())
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)

        if enabled:
            self._is_hovered = True
            self._animate_width(expanded=True)
            user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED | WS_EX_TRANSPARENT
            )
            play_async(sfx_bank.get("alert", b""))
        else:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style & ~WS_EX_TRANSPARENT)
            self._is_hovered = False
            self._alert_expanded = False
            self._animate_width(expanded=False)

        self.update()

    def nativeEvent(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                self.set_click_through(not self._click_through)
                return True, 0
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event) -> None:
        user32.UnregisterHotKey(int(self.winId()), HOTKEY_ID)

        if hasattr(self, "_telemetry_worker"):
            self._telemetry_worker.stop()
            self._telemetry_thread.quit()
            self._telemetry_thread.wait(2000)

        super().closeEvent(event)

    def _handle_new_telemetry(self, new_state: TelemetryState) -> None:
        """Slot receiving thread-safe state updates and firing alert chimes on state spikes."""
        self._telemetry = new_state

        if new_state.alert_banner and new_state.alert_banner != self._prev_alert:
            play_async(sfx_bank.get("alert", b""))
            if not self._click_through:
                self._alert_expanded = True
                self._animate_width(expanded=True)
                self._alert_timer.start(4000)

        self._prev_alert = new_state.alert_banner
        self._prev_mode = new_state.mode
        self._prev_net = new_state.network_status

    def _tick_animation(self) -> None:
        cursor_pos = QCursor.pos()
        if not self._click_through:
            hover_zone = (
                self.frameGeometry()
                if self._is_hovered
                else self._corner_rect(expanded=False)
            )
            now_hovered = hover_zone.contains(cursor_pos)
            if now_hovered != self._is_hovered:
                self._is_hovered = now_hovered
                self._animate_width(expanded=self._should_expand())

        self._skin.tick(cursor_pos, self._should_expand(), self._click_through)
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if not self._click_through:
            self._is_hovered = True
            self._animate_width(expanded=True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if not self._click_through:
            self._is_hovered = False
            self._animate_width(expanded=self._should_expand())

    def mousePressEvent(self, event) -> None:
        if self._click_through:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._skin.on_left_click()
            play_async(sfx_bank.get("boost", b""))
        elif event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(
                "QMenu { background:#161b22; color:#e6edf3; border:1px solid #30363d; "
                "font-family:'Consolas'; font-size:10pt; padding:4px; }"
                "QMenu::item:selected { background:#238636; }"
            )
            # Skin-specific actions
            for label, callback in self._skin.get_menu_actions():
                act = menu.addAction(label)
                act.triggered.connect(callback)

            menu.addSeparator()

            # Skin Switcher Submenu
            skin_menu = menu.addMenu("Switch Skin")
            op_act = skin_menu.addAction("Cyber Operator")
            pet_act = skin_menu.addAction("CyberPet")
            drone_act = skin_menu.addAction("Recon Drone")

            menu.addSeparator()
            open_gui_act = menu.addAction("Open Mission Control")
            game_act = menu.addAction("Pin Top-Right Game HUD (Ctrl+Alt+P)")
            quit_act = menu.addAction("Quit HUD")

            chosen = menu.exec(event.globalPosition().toPoint())
            if chosen == op_act:
                self.set_skin(OperatorSkin())
            elif chosen == pet_act:
                self.set_skin(CyberPetSkin())
            elif chosen == drone_act:
                self.set_skin(ReconDroneSkin())
            elif chosen == open_gui_act and self._on_open_gui is not None:
                self._on_open_gui()
            elif chosen == game_act:
                self.set_click_through(True)
            elif chosen == quit_act:
                self.close()
                QApplication.quit()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            self._skin.paint(
                painter,
                QRectF(self.rect()),
                self._telemetry,
                self._should_expand(),
                self._click_through,
            )
        finally:
            painter.end()
