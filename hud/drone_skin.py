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


class ReconDroneSkin(BaseSkin):
    """Tactical reconnaissance drone skin with gimbal reticle, thrusters, and scan cone."""

    DRONE_W = 168

    # Fixed Structural Palette
    HULL_DARK = QColor("#0d1117")
    HULL_MID = QColor("#161b22")
    PANEL_FILL = QColor(13, 17, 23, 242)
    TEXT_PRIMARY = QColor("#f0f6fc")
    TEXT_MUTED = QColor("#8b949e")

    # Theme Palettes
    ACCENT_NOMINAL = QColor("#3fb950")
    BORDER_NOMINAL = QColor("#2ea043")
    THRUSTER_NOMINAL = QColor("#58a6ff")

    ACCENT_HIGH_LOAD = QColor("#f85149")
    BORDER_HIGH_LOAD = QColor("#da3633")
    THRUSTER_HIGH_LOAD = QColor("#ff7b72")

    def __init__(self) -> None:
        # Procedural Animation & Kinematics State
        self._phase: float = 0.0
        self._ring_angle: float = 0.0
        self._aim_x: float = 0.0
        self._aim_y: float = 0.0
        self._bank_angle: float = 0.0
        self._recoil_y: float = 0.0

        self._action: str | None = None
        self._action_frames: int = 0
        self._action_total: int = 1

        self._heat_particles: list[list[float]] = []

        # Cached layout & state references for tick() kinematics
        self._last_rect: QRectF = QRectF(0.0, 0.0, float(self.DRONE_W), 136.0)
        self._is_high_load: bool = False

    def tick(self, cursor_pos: QPoint, is_hovered: bool, is_locked: bool) -> None:
        self._phase += 0.12

        # Reticle Spin
        spin_mult = 4.2 if (self._action == "GYRO" or self._is_high_load) else 1.0
        self._ring_angle = (self._ring_angle + 1.6 * spin_mult) % 360.0

        # Action & Recoil Kinematics
        target_recoil = 0.0
        if self._action_frames > 0:
            progress = 1.0 - (self._action_frames / max(1, self._action_total))
            if self._action == "BOOST":
                target_recoil = -math.sin(progress * math.pi) * 14.0

            self._action_frames -= 1
            if self._action_frames <= 0:
                self._action = None

        self._recoil_y += (target_recoil - self._recoil_y) * 0.25

        # Aim Vector & Banking
        cx = self._last_rect.right() - (self.DRONE_W / 2.0)
        cy = self._last_rect.center().y()
        dx = cursor_pos.x() - cx
        dy = cursor_pos.y() - cy
        dist = math.hypot(dx, dy) or 1.0

        target_x = max(-6.5, min(6.5, (dx / dist) * min(dist / 32.0, 6.5)))
        target_y = max(-4.5, min(4.5, (dy / dist) * min(dist / 32.0, 4.5)))

        self._aim_x += (target_x - self._aim_x) * 0.16
        self._aim_y += (target_y - self._aim_y) * 0.16
        self._bank_angle = self._aim_x * 1.1

        # Thermal Exhaust Particles during HIGH_LOAD
        if self._is_high_load and random.random() < 0.45:
            self._heat_particles.append([random.uniform(-24.0, 24.0), -26.0, 1.0])

        alive_particles: list[list[float]] = []
        for p in self._heat_particles:
            p[1] -= 1.1
            p[2] -= 0.035
            if p[2] > 0.0:
                alive_particles.append(p)
        self._heat_particles = alive_particles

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
        thruster = (
            self.THRUSTER_HIGH_LOAD if self._is_high_load else self.THRUSTER_NOMINAL
        )

        # 1. Expanded Telemetry HUD Panel (Left Side)
        if rect.width() > self.DRONE_W + 40:
            self._draw_telemetry_panel(painter, rect, telemetry, accent, border)

        # 2. Recon Drone Body (Right Side)
        hover_y = math.sin(self._phase * 0.95) * 3.5 + self._recoil_y
        dx = rect.right() - (self.DRONE_W / 2.0)
        dy = rect.top() + (rect.height() / 2.0) + 4.0 + hover_y

        # Laser Sweep Cone (drawn behind chassis)
        if self._action == "SCAN":
            self._draw_laser_scan_cone(painter, dx, dy, rect.bottom(), accent)

        # Ambient Engine Aura Glow
        self._draw_engine_aura(painter, dx, dy, thruster)

        # Rising Thermal Smoke Particles
        self._draw_thermal_particles(painter, dx, dy)

        # Local Transform for Drone Chassis
        painter.save()
        painter.translate(dx, dy)
        painter.rotate(self._bank_angle)

        self._draw_sensor_fin(painter, accent, border)
        self._draw_thruster_pods(painter, border, thruster)
        self._draw_stealth_hull(painter, border)
        self._draw_gimbal_reticle(painter, accent)

        painter.restore()

        # 3. Tactical Game Lock Pill
        if is_locked:
            self._draw_lock_pill(painter, dx, rect.bottom() - 22.0, accent)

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
            24.0,
            rect.width() - self.DRONE_W - 12.0,
            rect.height() - 42.0,
        )

        active_accent = self.ACCENT_HIGH_LOAD if telemetry.alert_banner else accent
        active_border = self.BORDER_HIGH_LOAD if telemetry.alert_banner else border

        painter.setBrush(self.PANEL_FILL)
        painter.setPen(QPen(active_border, 1.4))
        painter.drawRoundedRect(panel_rect, 10.0, 10.0)

        # Tactical Corner HUD Brackets
        bracket_pen = QPen(active_accent, 1.8)
        painter.setPen(bracket_pen)
        bx, by = 14.0, 32.0
        blen = 8.0
        painter.drawLine(QPointF(bx, by + blen), QPointF(bx, by))
        painter.drawLine(QPointF(bx, by), QPointF(bx + blen, by))
        rx = panel_rect.right() - 10.0
        painter.drawLine(QPointF(rx - blen, by), QPointF(rx, by))
        painter.drawLine(QPointF(rx, by), QPointF(rx, by + blen))
        bot_y = panel_rect.bottom() - 8.0
        painter.drawLine(QPointF(bx, bot_y - blen), QPointF(bx, bot_y))
        painter.drawLine(QPointF(bx, bot_y), QPointF(bx + blen, bot_y))

        clip_path = QPainterPath()
        clip_path.addRoundedRect(panel_rect, 10.0, 10.0)
        painter.save()
        painter.setClipPath(clip_path)

        pad_x = 24.0

        # Focused Single-Stat Alert View
        if telemetry.alert_banner:
            sub_caption = (
                "CONNECTION LOST — CHECK ADAPTER"
                if telemetry.alert_banner == "NETWORK DISCONNECTED"
                else "THRESHOLD EXCEEDED (>85%) — CHECK WORKLOAD"
            )
            painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
            painter.setPen(active_accent)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 23.0),
                "▲ CRITICAL TELEMETRY ALERT",
            )

            painter.setFont(QFont("Consolas", 13, QFont.Weight.Bold))
            painter.setPen(self.TEXT_PRIMARY)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 51.0),
                telemetry.alert_banner,
            )

            painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
            painter.setPen(active_accent)
            painter.drawText(
                QPointF(pad_x, panel_rect.top() + 73.0),
                sub_caption,
            )
            painter.restore()
            return

        # Header
        painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        painter.setPen(accent)
        painter.drawText(
            QPointF(pad_x, panel_rect.top() + 21.0),
            f"◈ RECON-01 // {telemetry.mode}",
        )

        # Core Readout (iGPU / dGPU Split)
        painter.setFont(QFont("Consolas", 10, QFont.Weight.DemiBold))
        painter.setPen(self.TEXT_PRIMARY)
        gpu_text = (
            f"iGPU {telemetry.igpu_pct}% / dGPU {telemetry.dgpu_pct}%"
            if telemetry.dgpu_active
            else f"iGPU {telemetry.igpu_pct}%"
        )
        readout = (
            f"CPU {telemetry.cpu_pct}% ({telemetry.cpu_temp}°C) | "
            f"{gpu_text} | RAM {telemetry.ram_pct}%"
        )
        painter.drawText(QPointF(pad_x, panel_rect.top() + 43.0), readout)

        # Sleek 5px CPU Load Progress Bar
        bar_w = max(60.0, panel_rect.width() - pad_x - 20.0)
        bar_rect = QRectF(pad_x, panel_rect.top() + 51.0, bar_w, 5.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 24))
        painter.drawRoundedRect(bar_rect, 2.5, 2.5)

        fill_ratio = max(0.0, min(1.0, telemetry.cpu_pct / 100.0))
        fill_rect = QRectF(
            bar_rect.left(), bar_rect.top(), bar_w * fill_ratio, 5.0
        )
        painter.setBrush(accent)
        painter.drawRoundedRect(fill_rect, 2.5, 2.5)

        # Status Line (Battery & Network)
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Normal))
        net_label = telemetry.network_status.value
        painter.setPen(
            self.ACCENT_HIGH_LOAD
            if telemetry.network_status == NetworkStatus.DISCONNECTED
            else self.TEXT_MUTED
        )
        painter.drawText(
            QPointF(pad_x, panel_rect.top() + 73.0),
            f"BAT {telemetry.battery_pct}%  |  NET {net_label}",
        )

        painter.restore()
        
    def _draw_laser_scan_cone(
        self,
        painter: QPainter,
        dx: float,
        dy: float,
        bottom_y: float,
        accent: QColor,
    ) -> None:
        progress = 1.0 - (self._action_frames / max(1, self._action_total))
        sweep_offset = math.sin(progress * math.pi * 4.0) * 38.0
        cone_bottom = max(dy + 35.0, bottom_y - 4.0)

        cone = QPolygonF(
            [
                QPointF(dx + self._aim_x * 0.5, dy + 8.0),
                QPointF(dx - 24.0 + sweep_offset, cone_bottom),
                QPointF(dx + 24.0 + sweep_offset, cone_bottom),
            ]
        )

        grad = QLinearGradient(QPointF(dx, dy + 8.0), QPointF(dx, cone_bottom))
        top_col = QColor(accent)
        top_col.setAlpha(135)
        bot_col = QColor(accent)
        bot_col.setAlpha(12)
        grad.setColorAt(0.0, top_col)
        grad.setColorAt(1.0, bot_col)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawPolygon(cone)

    def _draw_engine_aura(
        self, painter: QPainter, dx: float, dy: float, thruster: QColor
    ) -> None:
        grad = QRadialGradient(QPointF(dx, dy + 6.0), 74.0)
        core = QColor(thruster)
        core.setAlpha(45)
        edge = QColor(thruster)
        edge.setAlpha(0)
        grad.setColorAt(0.0, core)
        grad.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(dx, dy + 6.0), 74.0, 74.0)

    def _draw_thermal_particles(
        self, painter: QPainter, dx: float, dy: float
    ) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        for px, py, alpha in self._heat_particles:
            smoke = QColor(160, 175, 190, int(max(0.0, min(1.0, alpha)) * 135))
            painter.setBrush(smoke)
            radius = 3.0 + (1.0 - alpha) * 4.5
            painter.drawEllipse(QPointF(dx + px, dy + py), radius, radius)

    def _draw_sensor_fin(
        self, painter: QPainter, accent: QColor, border: QColor
    ) -> None:
        fin = QPolygonF(
            [
                QPointF(-8.0, -24.0),
                QPointF(-3.0, -38.0),
                QPointF(5.0, -38.0),
                QPointF(9.0, -24.0),
            ]
        )
        painter.setBrush(self.HULL_MID)
        painter.setPen(QPen(border, 1.4))
        painter.drawPolygon(fin)

        # Blinking strobe beacon at fin tip
        strobe_on = math.sin(self._phase * 2.6) > 0.2
        if strobe_on:
            painter.setPen(Qt.PenStyle.NoPen)
            glow = QColor(accent)
            glow.setAlpha(110)
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(1.0, -39.0), 6.0, 6.0)

            painter.setBrush(accent)
            painter.drawEllipse(QPointF(1.0, -39.0), 2.8, 2.8)

    def _draw_thruster_pods(
        self, painter: QPainter, border: QColor, thruster: QColor
    ) -> None:
        boost_mult = 1.65 if self._action == "BOOST" else 1.0
        flicker = (0.85 + 0.25 * math.sin(self._phase * 6.5)) * boost_mult
        plume_len = 16.0 * flicker

        for side in (-1.0, 1.0):
            pod_x = side * 52.0
            pod_rect = QRectF(pod_x - 8.0, -10.0, 16.0, 22.0)

            # Thruster nacelle
            painter.setBrush(self.HULL_MID)
            painter.setPen(QPen(border, 1.5))
            painter.drawRoundedRect(pod_rect, 4.0, 4.0)

            # Animated flickering plasma plume
            plume = QPolygonF(
                [
                    QPointF(pod_x - 5.5, 12.0),
                    QPointF(pod_x + 5.5, 12.0),
                    QPointF(pod_x, 12.0 + plume_len),
                ]
            )
            grad = QLinearGradient(
                QPointF(pod_x, 12.0), QPointF(pod_x, 12.0 + plume_len)
            )
            core = QColor(self.TEXT_PRIMARY)
            mid = QColor(thruster)
            tip = QColor(thruster)
            tip.setAlpha(0)
            grad.setColorAt(0.0, core)
            grad.setColorAt(0.35, mid)
            grad.setColorAt(1.0, tip)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawPolygon(plume)

    def _draw_stealth_hull(self, painter: QPainter, border: QColor) -> None:
        # Chamfered octagonal/hexagonal stealth hull (8 points)
        hull = QPolygonF(
            [
                QPointF(-30.0, -24.0),
                QPointF(30.0, -24.0),
                QPointF(46.0, -10.0),
                QPointF(46.0, 10.0),
                QPointF(30.0, 24.0),
                QPointF(-30.0, 24.0),
                QPointF(-46.0, 10.0),
                QPointF(-46.0, -10.0),
            ]
        )
        painter.setBrush(self.HULL_DARK)
        painter.setPen(QPen(border, 2.0))
        painter.drawPolygon(hull)

        # Inner armor bevel line
        bevel = QPolygonF(
            [
                QPointF(-26.0, -19.0),
                QPointF(26.0, -19.0),
                QPointF(40.0, -7.5),
                QPointF(40.0, 7.5),
                QPointF(26.0, 19.0),
                QPointF(-26.0, 19.0),
                QPointF(-40.0, 7.5),
                QPointF(-40.0, -7.5),
            ]
        )
        painter.setBrush(self.HULL_MID)
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.drawPolygon(bevel)

    def _draw_gimbal_reticle(self, painter: QPainter, accent: QColor) -> None:
        gx = self._aim_x
        gy = self._aim_y

        # Outer rotating ring with 3 arcs
        outer_rect = QRectF(gx - 18.0, gy - 18.0, 36.0, 36.0)
        painter.setBrush(Qt.PenStyle.NoBrush)
        painter.setPen(
            QPen(accent, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        )
        for i in range(3):
            start_deg = self._ring_angle + i * 120.0
            painter.drawArc(outer_rect, int(start_deg * 16), int(72 * 16))

        # Inner counter-rotating ring with 4 tick arcs
        inner_rect = QRectF(gx - 12.0, gy - 12.0, 24.0, 24.0)
        tick_color = QColor(accent)
        tick_color.setAlpha(185)
        painter.setPen(QPen(tick_color, 1.4))
        for i in range(4):
            start_deg = -self._ring_angle * 1.5 + i * 90.0
            painter.drawArc(inner_rect, int(start_deg * 16), int(40 * 16))

        # Glowing optic center lens
        lens_center = QPointF(gx, gy)
        grad = QRadialGradient(lens_center, 6.5)
        grad.setColorAt(0.0, self.TEXT_PRIMARY)
        grad.setColorAt(0.55, accent)
        edge = QColor(accent)
        edge.setAlpha(40)
        grad.setColorAt(1.0, edge)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(lens_center, 6.5, 6.5)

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
        self.trigger_action("BOOST")

    def trigger_action(self, action_name: str) -> None:
        if action_name == "BOOST":
            self._action = "BOOST"
            self._action_frames = 45
            self._action_total = 45
        elif action_name == "SCAN":
            self._action = "SCAN"
            self._action_frames = 120
            self._action_total = 120
        elif action_name == "GYRO":
            self._action = "GYRO"
            self._action_frames = 75
            self._action_total = 75

    def get_menu_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            ("Laser Sweep [SCAN]", lambda: self.trigger_action("SCAN")),
            ("Thruster Pulse [BOOST]", lambda: self.trigger_action("BOOST")),
            ("Gyro Calibrate [GYRO]", lambda: self.trigger_action("GYRO")),
        ]