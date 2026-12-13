import math
import random
from collections.abc import Callable

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient

from .skin_base import BaseSkin, NetworkStatus, TelemetryState


class CyberPetSkin(BaseSkin):
    """Organic floating cyber-pet skin with cursor tracking, squashes, and emotes."""

    PET_W = 156

    # Fixed Structural Palette
    BODY_COLOR = QColor("#111720")
    VISOR_COLOR = QColor("#090d13")
    PANEL_FILL = QColor(17, 23, 32, 240)
    TEXT_PRIMARY = QColor("#e6edf3")
    TEXT_MUTED = QColor("#8b949e")

    # Theme Palettes
    ACCENT_NOMINAL = QColor("#3fb950")
    BORDER_NOMINAL = QColor("#2ea043")
    ACCENT_HIGH_LOAD = QColor("#f85149")
    BORDER_HIGH_LOAD = QColor("#da3633")

    def __init__(self) -> None:
        # Procedural Animation State
        self._phase: float = 0.0
        self._blink_frames: int = 0
        self._eye_offset_x: float = 0.0
        self._eye_offset_y: float = 0.0
        self._squash_x: float = 1.0
        self._squash_y: float = 1.0
        self._hop_y: float = 0.0
        self._sweat_y: float = 0.0

        self._current_action: str | None = None
        self._action_frames: int = 0

        # Cached layout & state references for tick() kinematics
        self._last_rect: QRectF = QRectF(0.0, 0.0, float(self.PET_W), 136.0)
        self._is_high_load: bool = False

    def tick(self, cursor_pos: QPoint, is_hovered: bool, is_locked: bool) -> None:
        self._phase += 0.11

        # Random periodic blink when idle
        if self._blink_frames > 0:
            self._blink_frames -= 1
        elif self._current_action is None and random.random() < 0.008:
            self.trigger_action("BLINK")

        # Action Kinematics
        if self._action_frames > 0:
            if self._current_action == "BOOP":
                progress = 1.0 - (self._action_frames / 55.0)
                hop_wave = abs(math.sin(progress * math.pi * 2.0))
                self._hop_y = -hop_wave * 11.0 * (1.0 - progress)
                if hop_wave > 0.7:
                    self._squash_x = 0.92
                    self._squash_y = 1.08

            self._action_frames -= 1
            if self._action_frames <= 0:
                self._current_action = None
                self._hop_y = 0.0

        # Spring Lerp squash back to 1.0
        self._squash_x += (1.0 - self._squash_x) * 0.22
        self._squash_y += (1.0 - self._squash_y) * 0.22

        # Cursor Vector & Leash
        cx = self._last_rect.right() - (self.PET_W / 2.0)
        cy = self._last_rect.center().y()
        dx = cursor_pos.x() - cx
        dy = cursor_pos.y() - cy
        dist = math.hypot(dx, dy) or 1.0

        target_x = max(-5.0, min(5.0, (dx / dist) * min(dist / 35.0, 5.0)))
        target_y = max(-3.5, min(3.5, (dy / dist) * min(dist / 35.0, 3.5)))

        self._eye_offset_x += (target_x - self._eye_offset_x) * 0.16
        self._eye_offset_y += (target_y - self._eye_offset_y) * 0.16

        # High-load sweat drop animation
        if self._is_high_load:
            self._sweat_y = (self._sweat_y + 0.55) % 20.0
        else:
            self._sweat_y = 0.0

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

        # 1. Expanded Telemetry Panel (Left Side)
        if rect.width() > self.PET_W + 40:
            self._draw_telemetry_panel(painter, rect, telemetry, accent, border)

        # 2. Floating CyberPet Character (Right Side)
        float_y = math.sin(self._phase * 0.9) * 4.0 + self._hop_y
        pet_cx = rect.right() - (self.PET_W / 2.0)
        pet_cy = rect.top() + (rect.height() / 2.0) + 6.0 + float_y

        self._draw_ground_shadow(painter, pet_cx, rect.bottom() - 12.0, float_y)
        self._draw_ambient_aura(painter, pet_cx, pet_cy, accent)

        painter.save()
        painter.translate(pet_cx, pet_cy)
        painter.scale(self._squash_x, self._squash_y)

        self._draw_antenna(painter, accent)
        self._draw_body_and_visor(painter, border)
        self._draw_paws(painter, border)
        self._draw_face(painter, accent)

        painter.restore()

        # 3. Game Lock Pill
        if is_locked:
            self._draw_lock_pill(painter, pet_cx, rect.bottom() - 22.0, accent)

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
            rect.width() - self.PET_W - 12.0,
            rect.height() - 44.0,
        )

        # Pulsing border glow (uses crimson border when an alert is active)
        base_border = self.BORDER_HIGH_LOAD if telemetry.alert_banner else border
        pulse = 0.55 + 0.45 * math.sin(self._phase * 1.5)
        glow_border = QColor(base_border)
        glow_border.setAlpha(int(150 + 105 * pulse))

        painter.setBrush(self.PANEL_FILL)
        painter.setPen(QPen(glow_border, 1.5))
        painter.drawRoundedRect(panel_rect, 14.0, 14.0)

        # Clip text safely inside panel bounds
        clip_path = QPainterPath()
        clip_path.addRoundedRect(panel_rect, 14.0, 14.0)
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

        # Line 1: Mode Header
        header_font = QFont("Consolas", 9, QFont.Weight.Bold)
        painter.setFont(header_font)
        painter.setPen(accent)
        painter.drawText(
            QPointF(pad_x, panel_rect.top() + 22.0),
            f"● SYSPULSE // {telemetry.mode}",
        )

        # Line 2: Core Metrics (iGPU / dGPU Split)
        metrics_font = QFont("Consolas", 10, QFont.Weight.DemiBold)
        painter.setFont(metrics_font)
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

        # Line 3: Battery & Network Status
        sub_font = QFont("Consolas", 8, QFont.Weight.Normal)
        painter.setFont(sub_font)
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


    def _draw_ground_shadow(
        self, painter: QPainter, cx: float, ground_y: float, float_y: float
    ) -> None:
        # Shrink shadow slightly as pet rises
        scale = max(0.65, min(1.15, 1.0 + (float_y / 30.0)))
        shadow_w = 64.0 * scale
        shadow_h = 10.0 * scale
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int(90 * scale)))
        painter.drawEllipse(
            QRectF(cx - shadow_w / 2.0, ground_y - shadow_h / 2.0, shadow_w, shadow_h)
        )

    def _draw_ambient_aura(
        self, painter: QPainter, cx: float, cy: float, accent: QColor
    ) -> None:
        grad = QRadialGradient(QPointF(cx, cy), 68.0)
        core = QColor(accent)
        core.setAlpha(48)
        edge = QColor(accent)
        edge.setAlpha(0)
        grad.setColorAt(0.0, core)
        grad.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), 68.0, 68.0)

    def _draw_antenna(self, painter: QPainter, accent: QColor) -> None:
        sway_x = math.sin(self._phase * 1.4) * 5.0
        base = QPointF(0.0, -34.0)
        tip = QPointF(sway_x, -50.0)

        painter.setPen(QPen(QColor("#8b949e"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(base, tip)

        # Glowing antenna orb
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(accent)
        glow.setAlpha(90)
        painter.setBrush(glow)
        painter.drawEllipse(tip, 7.5, 7.5)

        painter.setBrush(accent)
        painter.drawEllipse(tip, 4.0, 4.0)

    def _draw_body_and_visor(self, painter: QPainter, border: QColor) -> None:
        # Outer organic squircle body
        painter.setBrush(self.BODY_COLOR)
        painter.setPen(QPen(border, 2.0))
        painter.drawRoundedRect(QRectF(-47.0, -34.0, 94.0, 68.0), 32.0, 30.0)

        # Inner dark visor
        painter.setBrush(self.VISOR_COLOR)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.drawRoundedRect(QRectF(-36.0, -21.0, 72.0, 44.0), 18.0, 18.0)

    def _draw_paws(self, painter: QPainter, border: QColor) -> None:
        painter.setBrush(self.BODY_COLOR)
        painter.setPen(QPen(border, 1.8))

        paw_bob = math.sin(self._phase * 1.3 + 0.8) * 2.5

        # Left Paw (waves upward during "WAVE" emote)
        if self._current_action == "WAVE":
            wave_osc = math.sin(self._phase * 4.5) * 6.0
            left_rect = QRectF(-56.0 + wave_osc * 0.4, -22.0 + wave_osc * 0.5, 16.0, 14.0)
        else:
            left_rect = QRectF(-53.0, 14.0 + paw_bob, 16.0, 13.0)

        # Right Paw
        right_rect = QRectF(37.0, 14.0 - paw_bob, 16.0, 13.0)

        painter.drawRoundedRect(left_rect, 7.0, 7.0)
        painter.drawRoundedRect(right_rect, 7.0, 7.0)

    def _draw_face(self, painter: QPainter, accent: QColor) -> None:
        visor_rect = QRectF(-36.0, -21.0, 72.0, 44.0)
        face_font = QFont("Consolas", 13, QFont.Weight.Bold)
        painter.setFont(face_font)
        painter.setPen(accent)

        if self._current_action == "BOOP":
            painter.drawText(visor_rect, Qt.AlignmentFlag.AlignCenter, "^_^")
        elif self._blink_frames > 0:
            painter.drawText(visor_rect, Qt.AlignmentFlag.AlignCenter, "-_-")
        elif self._is_high_load:
            painter.drawText(visor_rect, Qt.AlignmentFlag.AlignCenter, "O_O")
            # Animated blue sweat drop on right temple
            drop_x = 27.0
            drop_y = -13.0 + self._sweat_y
            drop_alpha = int(230 * (1.0 - self._sweat_y / 20.0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(88, 166, 255, max(0, drop_alpha)))
            painter.drawEllipse(QPointF(drop_x, drop_y), 2.6, 3.8)
        else:
            # Nominal expressive eyes tracking cursor + subtle mouth
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)

            ex = self._eye_offset_x
            ey = self._eye_offset_y
            painter.drawEllipse(QPointF(-15.0 + ex, -2.0 + ey), 4.5, 5.2)
            painter.drawEllipse(QPointF(15.0 + ex, -2.0 + ey), 4.5, 5.2)

            painter.setPen(
                QPen(accent, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            painter.drawLine(
                QPointF(-4.0 + ex * 0.6, 9.0 + ey * 0.6),
                QPointF(4.0 + ex * 0.6, 9.0 + ey * 0.6),
            )

    def _draw_lock_pill(
        self, painter: QPainter, cx: float, bottom_y: float, accent: QColor
    ) -> None:
        pill_rect = QRectF(cx - 44.0, bottom_y, 88.0, 18.0)
        painter.setBrush(QColor(13, 17, 23, 225))
        painter.setPen(QPen(accent, 1.2))
        painter.drawRoundedRect(pill_rect, 9.0, 9.0)

        painter.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        painter.setPen(accent)
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, "[GAME LOCK]")

    def on_left_click(self) -> None:
        self.trigger_action("BOOP")

    def trigger_action(self, action_name: str) -> None:
        if action_name == "BOOP":
            self._current_action = "BOOP"
            self._action_frames = 55
            self._squash_x = 1.18
            self._squash_y = 0.82
        elif action_name == "WAVE":
            self._current_action = "WAVE"
            self._action_frames = 110
        elif action_name == "BLINK":
            self._blink_frames = 7

    def get_menu_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            ("Wave \\(o_o)", lambda: self.trigger_action("WAVE")),
            ("Boop (^_^)", lambda: self.trigger_action("BOOP")),
        ]
