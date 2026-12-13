import math
import random
from collections.abc import Callable

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

from .skin_base import BaseSkin, NetworkStatus, TelemetryState

class OperatorSkin(BaseSkin):
    """Stylized Cyber Operator / Netrunner bust skin with AR visor tracking and emotes."""

    OPERATOR_W = 160

    # Fixed Structural Palette
    SUIT_DARK = QColor("#0d1117")
    SUIT_MID = QColor("#161b22")
    SKIN_TONE = QColor("#1f2937")
    HAIR_COLOR = QColor("#090d13")
    VISOR_GLASS = QColor(10, 15, 24, 235)
    PANEL_FILL = QColor(13, 17, 23, 242)
    TEXT_PRIMARY = QColor("#f0f6fc")
    TEXT_MUTED = QColor("#8b949e")

    # Theme Palettes (Cyan/Emerald Nominal vs Crimson High Load)
    ACCENT_NOMINAL = QColor("#3fb950")
    BORDER_NOMINAL = QColor("#2ea043")
    VISOR_NOMINAL = QColor("#58a6ff")

    ACCENT_HIGH_LOAD = QColor("#f85149")
    BORDER_HIGH_LOAD = QColor("#da3633")
    VISOR_HIGH_LOAD = QColor("#ff7b72")

    def __init__(self) -> None:
        # Procedural Animation State
        self._phase: float = 0.0
        self._head_tilt: float = 0.0
        self._nod_offset: float = 0.0
        self._gaze_x: float = 0.0
        self._gaze_y: float = 0.0
        self._blink_frames: int = 0

        self._action: str | None = None
        self._action_frames: int = 0
        self._action_total: int = 1

        # Cached layout & state references for tick() kinematics
        self._last_rect: QRectF = QRectF(0.0, 0.0, float(self.OPERATOR_W), 136.0)
        self._is_high_load: bool = False

    def tick(self, cursor_pos: QPoint, is_hovered: bool, is_locked: bool) -> None:
        self._phase += 0.10

        # Periodic visor blink
        if self._blink_frames > 0:
            self._blink_frames -= 1
        elif self._action is None and random.random() < 0.007:
            self._blink_frames = 6

        # Action Kinematics
        target_nod = 0.0
        if self._action_frames > 0:
            progress = 1.0 - (self._action_frames / max(1, self._action_total))
            if self._action == "NOD":
                target_nod = math.sin(progress * math.pi * 3.0) * 5.5

            self._action_frames -= 1
            if self._action_frames <= 0:
                self._action = None

        self._nod_offset += (target_nod - self._nod_offset) * 0.25

        # Cursor Gaze & Subtle Head Tilt
        cx = self._last_rect.right() - (self.OPERATOR_W / 2.0)
        cy = self._last_rect.center().y() - 6.0
        dx = cursor_pos.x() - cx
        dy = cursor_pos.y() - cy
        dist = math.hypot(dx, dy) or 1.0

        target_gx = max(-6.0, min(6.0, (dx / dist) * min(dist / 35.0, 6.0)))
        target_gy = max(-3.0, min(3.0, (dy / dist) * min(dist / 35.0, 3.0)))

        self._gaze_x += (target_gx - self._gaze_x) * 0.16
        self._gaze_y += (target_gy - self._gaze_y) * 0.16
        self._head_tilt = self._gaze_x * 0.85

    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        telemetry: TelemetryState,
        is_hovered: bool,
        is_locked: bool,
    ) -> None:
        self._last_rect = QRectF(rect)
        self._is_high_load = telemetry.mode == "HIGH_LOAD"

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        accent = self.ACCENT_HIGH_LOAD if self._is_high_load else self.ACCENT_NOMINAL
        border = self.BORDER_HIGH_LOAD if self._is_high_load else self.BORDER_NOMINAL
        visor_glow = self.VISOR_HIGH_LOAD if self._is_high_load else self.VISOR_NOMINAL

        # 1. Expanded Netrunner Telemetry Panel (Left Side)
        if rect.width() > self.OPERATOR_W + 40:
            self._draw_telemetry_panel(painter, rect, telemetry, accent, border)

        # 2. Cyber Operator Bust (Right Side)
        ox = rect.right() - (self.OPERATOR_W / 2.0)
        oy = rect.top() + (rect.height() / 2.0) + 12.0
        breathe_y = math.sin(self._phase * 0.8) * 1.8

        self._draw_backdrop_aura(painter, ox, oy - 8.0, visor_glow)

        # Clip character cleanly above bottom edge
        char_box = QRectF(
            rect.right() - self.OPERATOR_W, rect.top(), float(self.OPERATOR_W), rect.height() - 4.0
        )
        clip_path = QPainterPath()
        clip_path.addRoundedRect(char_box, 12.0, 12.0)
        painter.save()
        painter.setClipPath(clip_path)

        # Shoulders & Tactical Collar (subtle breathing)
        painter.save()
        painter.translate(ox, oy + breathe_y)
        self._draw_shoulders_and_collar(painter, accent, border)
        painter.restore()

        # Articulated Head + AR Visor (tilts toward cursor + nods)
        painter.save()
        painter.translate(ox + self._gaze_x * 0.35, oy - 22.0 + breathe_y + self._nod_offset)
        painter.rotate(self._head_tilt)
        self._draw_head_and_hair(painter, border)
        self._draw_ar_visor(painter, visor_glow, accent)
        self._draw_comms_headset(painter, accent, border)
        painter.restore()

        painter.restore()

        # 3. Game Lock Pill
        if is_locked:
            self._draw_lock_pill(painter, ox, rect.bottom() - 22.0, accent)

        painter.restore()

    def _draw_telemetry_panel(
        self,
        painter: QPainter,
        rect: QRectF,
        telemetry: TelemetryState,
        accent: QColor,
        border: QColor,
    ) -> None:
        panel_rect = QRectF(
            4.0,
            26.0,
            rect.width() - self.OPERATOR_W - 12.0,
            rect.height() - 44.0,
        )

        active_border = self.BORDER_HIGH_LOAD if telemetry.alert_banner else border
        painter.setBrush(self.PANEL_FILL)
        painter.setPen(QPen(active_border, 1.5))
        painter.drawRoundedRect(panel_rect, 12.0, 12.0)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(panel_rect, 12.0, 12.0)
        painter.save()
        painter.setClipPath(clip_path)

        pad_x = panel_rect.left() + 16.0

        # Focused Single-Stat Alert View
        if telemetry.alert_banner:
            alert_color = self.ACCENT_HIGH_LOAD
            sub_caption = (
                "CONNECTION LOST — CHECK ADAPTER"
                if telemetry.alert_banner == "NETWORK DISCONNECTED"
                else "THRESHOLD EXCEEDED (>85%) — CHECK WORKLOAD"
            )
            painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
            painter.setPen(alert_color)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 24.0),
                "▲ CRITICAL TELEMETRY ALERT",
            )

            painter.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
            painter.setPen(self.TEXT_PRIMARY)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 52.0),
                telemetry.alert_banner,
            )

            painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
            painter.setPen(alert_color)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 72.0),
                sub_caption,
            )
            painter.restore()
            return

        # Line 1: Netrunner Link Header
        painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        painter.setPen(accent)
        painter.drawText(
            QPointF(pad_x, panel_rect.top() + 22.0),
            f"◈ NETLINK // {telemetry.mode}",
        )

        # Line 2: Core Metrics (iGPU / dGPU Split)
        painter.setFont(QFont("Consolas", 10, QFont.Weight.DemiBold))
        painter.setPen(self.TEXT_PRIMARY)
        gpu_text = (
            f"iGPU {telemetry.igpu_pct}% / dGPU {telemetry.dgpu_pct}%"
            if telemetry.dgpu_active
            else f"iGPU {telemetry.igpu_pct}%"
        )
        metrics_str = (
            f"CPU {telemetry.cpu_pct}% ({telemetry.cpu_temp}°C) | "
            f"{gpu_text} | RAM {telemetry.ram_pct}%"
        )
        painter.drawText(QPointF(pad_x, panel_rect.top() + 47.0), metrics_str)

        # Line 3: Battery & Network
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
        net_label = telemetry.network_status.value
        painter.setPen(
            self.ACCENT_HIGH_LOAD
            if telemetry.network_status == NetworkStatus.DISCONNECTED
            else self.TEXT_MUTED
        )
        painter.drawText(
            QPointF(pad_x, panel_rect.top() + 70.0),
            f"BAT {telemetry.battery_pct}%  |  NET {net_label}",
        )

        painter.restore()



    def _draw_backdrop_aura(
        self, painter: QPainter, cx: float, cy: float, glow_color: QColor
    ) -> None:
        grad = QRadialGradient(QPointF(cx, cy), 68.0)
        core = QColor(glow_color)
        core.setAlpha(45)
        edge = QColor(glow_color)
        edge.setAlpha(0)
        grad.setColorAt(0.0, core)
        grad.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), 68.0, 68.0)

    def _draw_shoulders_and_collar(
        self, painter: QPainter, accent: QColor, border: QColor
    ) -> None:
        # Neck
        painter.setBrush(self.SKIN_TONE)
        painter.setPen(QPen(border, 1.4))
        painter.drawRoundedRect(QRectF(-11.0, -14.0, 22.0, 24.0), 6.0, 6.0)

        # Jacket Shoulders
        shoulders = QPolygonF(
            [
                QPointF(-46.0, 44.0),
                QPointF(-38.0, 12.0),
                QPointF(-16.0, 4.0),
                QPointF(16.0, 4.0),
                QPointF(38.0, 12.0),
                QPointF(46.0, 44.0),
            ]
        )
        painter.setBrush(self.SUIT_DARK)
        painter.setPen(QPen(border, 1.8))
        painter.drawPolygon(shoulders)

        # High-tech Jacket Collar Trim
        painter.setPen(QPen(accent, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(-18.0, 5.0), QPointF(-8.0, 24.0))
        painter.drawLine(QPointF(18.0, 5.0), QPointF(8.0, 24.0))

        # Chest Status Core Line
        painter.drawLine(QPointF(-12.0, 32.0), QPointF(12.0, 32.0))

    def _draw_head_and_hair(self, painter: QPainter, border: QColor) -> None:
        # Back Hair Silhouette
        painter.setBrush(self.HAIR_COLOR)
        painter.setPen(QPen(border, 1.4))
        painter.drawRoundedRect(QRectF(-25.0, -32.0, 50.0, 46.0), 22.0, 20.0)

        # Face / Jawline
        face = QPolygonF(
            [
                QPointF(-20.0, -14.0),
                QPointF(20.0, -14.0),
                QPointF(18.0, 10.0),
                QPointF(7.0, 21.0),
                QPointF(-7.0, 21.0),
                QPointF(-18.0, 10.0),
            ]
        )
        painter.setBrush(self.SKIN_TONE)
        painter.setPen(QPen(border, 1.6))
        painter.drawPolygon(face)

        # Stylized Cyber Hair Fringe / Bangs
        hair_top = QPolygonF(
            [
                QPointF(-24.0, -12.0),
                QPointF(-22.0, -28.0),
                QPointF(0.0, -34.0),
                QPointF(22.0, -28.0),
                QPointF(24.0, -12.0),
                QPointF(10.0, -18.0),
                QPointF(-2.0, -11.0),
                QPointF(-13.0, -17.0),
            ]
        )
        painter.setBrush(self.HAIR_COLOR)
        painter.setPen(QPen(border, 1.4))
        painter.drawPolygon(hair_top)

    def _draw_ar_visor(
        self, painter: QPainter, visor_glow: QColor, accent: QColor
    ) -> None:
        # Wrap-around Tactical AR Visor
        visor_rect = QRectF(-23.0, -9.0, 46.0, 15.0)
        painter.setBrush(self.VISOR_GLASS)
        painter.setPen(QPen(visor_glow, 1.6))
        painter.drawRoundedRect(visor_rect, 6.0, 6.0)

        # Subtle Diagonal Glass Reflection
        grad = QLinearGradient(visor_rect.topLeft(), visor_rect.bottomRight())
        sheen = QColor(255, 255, 255, 42)
        clear = QColor(255, 255, 255, 0)
        grad.setColorAt(0.0, sheen)
        grad.setColorAt(0.5, clear)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(visor_rect, 6.0, 6.0)

        # Digital Eyes / HUD Readout Inside Visor
        gx = self._gaze_x * 0.75
        gy = self._gaze_y * 0.55

        if self._action == "PING":
            # Scanning sweep bar across visor
            progress = 1.0 - (self._action_frames / max(1, self._action_total))
            scan_x = -17.0 + math.sin(progress * math.pi * 4.0) * 17.0
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(scan_x - 3.0, -6.0, 6.0, 9.0), 2.0, 2.0)
        elif self._blink_frames > 0:
            # Closed digital eye lines
            painter.setPen(QPen(visor_glow, 1.6))
            painter.drawLine(
                QPointF(-14.0 + gx, -1.5 + gy), QPointF(-6.0 + gx, -1.5 + gy)
            )
            painter.drawLine(
                QPointF(6.0 + gx, -1.5 + gy), QPointF(14.0 + gx, -1.5 + gy)
            )
        else:
            # Glowing cyber eyes tracking cursor
            painter.setBrush(visor_glow)
            painter.drawRoundedRect(QRectF(-14.0 + gx, -4.5 + gy, 7.5, 5.5), 2.0, 2.0)
            painter.drawRoundedRect(QRectF(6.5 + gx, -4.5 + gy, 7.5, 5.5), 2.0, 2.0)

        # Subtle Mouth Expression
        painter.setPen(
            QPen(QColor("#8b949e"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        if self._action == "NOD":
            painter.drawArc(QRectF(-4.0, 9.0, 8.0, 5.0), 190 * 16, 160 * 16)
        else:
            painter.drawLine(QPointF(-3.5, 12.0), QPointF(3.5, 12.0))

    def _draw_comms_headset(
        self, painter: QPainter, accent: QColor, border: QColor
    ) -> None:
        # Left Ear Comms Pod
        ear_rect = QRectF(-26.5, -10.0, 6.0, 16.0)
        painter.setBrush(self.SUIT_MID)
        painter.setPen(QPen(border, 1.4))
        painter.drawRoundedRect(ear_rect, 3.0, 3.0)

        # Glowing Status LED on Headset
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(QPointF(-23.5, -2.0), 1.8, 1.8)

        # Mic Boom toward cheek
        painter.setPen(
            QPen(QColor("#8b949e"), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawLine(QPointF(-23.5, 4.0), QPointF(-13.0, 12.0))

    def _draw_lock_pill(
        self, painter: QPainter, cx: float, bottom_y: float, accent: QColor
    ) -> None:
        pill_rect = QRectF(cx - 46.0, bottom_y, 92.0, 18.0)
        painter.setBrush(QColor(13, 17, 23, 230))
        painter.setPen(QPen(accent, 1.2))
        painter.drawRoundedRect(pill_rect, 9.0, 9.0)

        painter.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        painter.setPen(accent)
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, "[HUD LOCKED]")

    def on_left_click(self) -> None:
        self.trigger_action("NOD")

    def trigger_action(self, action_name: str) -> None:
        if action_name == "NOD":
            self._action = "NOD"
            self._action_frames = 45
            self._action_total = 45
        elif action_name == "PING":
            self._action = "PING"
            self._action_frames = 85
            self._action_total = 85
        elif action_name == "BLINK":
            self._blink_frames = 6

    def get_menu_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            ("Acknowledge [NOD]", lambda: self.trigger_action("NOD")),
            ("Visor Scan [PING]", lambda: self.trigger_action("PING")),
            ("Blink [BLINK]", lambda: self.trigger_action("BLINK")),
        ]
