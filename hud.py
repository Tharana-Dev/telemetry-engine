import sys
import warnings

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from hud.audio import play_async, sfx_bank
from hud.hud_window import HudWindow
from hud.operator_skin import OperatorSkin
from ui.system_probe import GetData


# Silence PySide6 + pyqtgraph signal-disconnect RuntimeWarning during teardown
warnings.filterwarnings(
    "ignore",
    message=r".*Failed to disconnect.*",
    category=RuntimeWarning,
)


class StartupSplash(QWidget):
    """Frameless tactical loading rectangle showing app title, hardware probe, and boot bar."""

    WIDTH = 460
    HEIGHT = 195

    def __init__(self, on_finished) -> None:
        super().__init__()
        self._on_finished = on_finished
        self._progress = 10
        self._status_text = "INITIALIZING TELEMETRY ENGINE..."
        self._hw_summary = "PROBING SYSTEM HARDWARE..."

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(self.WIDTH, self.HEIGHT)
        self._center_on_screen()

        self._step_idx = 0
        self._boot_steps = [
            (30, "BINDING WIN32 KERNEL, POWRPROF & PDH COUNTERS..."),
            (65, "CALIBRATING CPU / iGPU / dGPU THERMAL SENSORS..."),
            (90, "MOUNTING TACTICAL HUD SKINS & AUDIO BANK..."),
            (100, "MISSION CONTROL ONLINE."),
        ]

        # Probe basic machine data on first tick so the splash paints immediately
        QTimer.singleShot(80, self._probe_system)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance_boot)
        self._timer.start(300)

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - (self.WIDTH // 2),
                geo.center().y() - (self.HEIGHT // 2),
            )

    def _probe_system(self) -> None:
        try:
            profile = GetData().collect()
            self._hw_summary = (
                f"{profile.hostname}  |  {profile.cpu_summary}  |  "
                f"{profile.ram_total_gb} GB RAM  |  {profile.net_interface}"
            )
        except Exception:
            self._hw_summary = "HOST: WIN32 NATIVE TELEMETRY READY"
        self.update()


    def _advance_boot(self) -> None:
        if self._step_idx < len(self._boot_steps):
            self._progress, self._status_text = self._boot_steps[self._step_idx]
            self._step_idx += 1
            self.update()
        else:
            self._timer.stop()
            play_async(sfx_bank.get("success", b""))
            self.close()
            self._on_finished()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(4.0, 4.0, self.WIDTH - 8.0, self.HEIGHT - 8.0)
        accent = QColor("#3fb950")
        border = QColor("#2ea043")

        # Main dark card
        painter.setBrush(QColor(13, 17, 23, 246))
        painter.setPen(QPen(border, 1.6))
        painter.drawRoundedRect(rect, 14.0, 14.0)

        # Tactical corner brackets
        painter.setPen(QPen(accent, 2.0))
        painter.drawLine(QPointF(16.0, 28.0), QPointF(16.0, 16.0))
        painter.drawLine(QPointF(16.0, 16.0), QPointF(28.0, 16.0))
        painter.drawLine(QPointF(self.WIDTH - 28.0, 16.0), QPointF(self.WIDTH - 16.0, 16.0))
        painter.drawLine(QPointF(self.WIDTH - 16.0, 16.0), QPointF(self.WIDTH - 16.0, 28.0))

        # App Name & Subtitle
        painter.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
        painter.setPen(QColor("#f0f6fc"))
        painter.drawText(QPointF(24.0, 44.0), "TELEMETRY MISSION CONTROL")

        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.setPen(accent)
        painter.drawText(QPointF(24.0, 62.0), "SYSPULSE ENGINE // WIN32 OVERLAY HUD")

        # Live Hardware Data Line
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
        painter.setPen(QColor("#8b949e"))
        painter.drawText(
            QRectF(24.0, 72.0, self.WIDTH - 48.0, 18.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._hw_summary,
        )

        # Current Boot Step
        painter.setFont(QFont("Consolas", 9, QFont.Weight.DemiBold))
        painter.setPen(QColor("#e6edf3"))
        painter.drawText(QPointF(24.0, 118.0), f"▸ {self._status_text}")

        # Progress Bar Track
        bar_x, bar_y = 24.0, 132.0
        bar_w, bar_h = self.WIDTH - 48.0, 8.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 24))
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 4.0, 4.0)

        # Progress Bar Fill
        fill_w = bar_w * (self._progress / 100.0)
        painter.setBrush(accent)
        painter.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 4.0, 4.0)

        # Boot Percentage Footer
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
        painter.setPen(QColor("#8b949e"))
        painter.drawText(
            QRectF(bar_x, 148.0, bar_w, 20.0),
            Qt.AlignmentFlag.AlignRight,
            f"BOOT SEQ: {self._progress}%",
        )


def main() -> None:
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("telemetry.ico"))
    app.setQuitOnLastWindowClosed(False)

    state: dict[str, QWidget | None] = {"hud": None, "dashboard": None}

    def open_mission_control() -> None:
        from gui import WelcomeWindow

        if state["dashboard"] is None:
            win = WelcomeWindow()
            state["dashboard"] = win

        dash = state["dashboard"]
        screen_rect = app.primaryScreen().availableGeometry()
        if screen_rect.width() <= 1440 or screen_rect.height() <= 900:
            dash.showMaximized()
        else:
            dash.resize(1200, 850)
            dash.showNormal()

        dash.raise_()
        dash.activateWindow()

    def launch_hud() -> None:
        hud = HudWindow(initial_skin=OperatorSkin(), on_open_gui=open_mission_control)
        state["hud"] = hud
        hud.show()


    splash = StartupSplash(on_finished=launch_hud)
    splash.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
