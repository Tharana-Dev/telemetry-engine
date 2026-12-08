import math

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ui.personalization import current_theme, current_username, greeting_for_now
from ui.system_probe import SystemProfile
from ui.theme import ThemeFonts


class AmbientWaveWidget(QWidget):
    """A smooth, glowing waveform that breathes across the screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.time = 0.0
        self.setFixedHeight(80)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)

    def _tick(self):
        self.time += 0.08
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        accent = QColor(current_theme().highlight)
        painter.setPen(Qt.PenStyle.NoPen)

        width = self.width()
        height = self.height()
        num_bars = 40
        bar_width = width / num_bars
        spacing = 4

        for i in range(num_bars):
            val1 = math.sin(self.time + i * 0.3)
            val2 = math.sin(self.time * 0.6 + i * 0.15)
            normalized = (val1 + val2 + 2) / 4
            bar_height = height * (0.15 + (normalized * 0.85))

            x = i * bar_width + spacing / 2
            y = height - bar_height

            edge_dist = abs((num_bars / 2) - i) / (num_bars / 2)
            alpha = int(255 * (1 - edge_dist**2))

            painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), alpha))
            rect = QRectF(x, y, bar_width - spacing, bar_height)
            painter.drawRoundedRect(rect, 3, 3)


class LaunchpadPanel(QWidget):
    """Right-hand launchpad showing native syspulse engine status and App Guide."""

    start_requested = Signal(str, bool)

    def __init__(
        self, profile: SystemProfile | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        self._init_header(layout)
        self._init_engine_card(layout)

        layout.addStretch()

        self._init_hero_panel(layout)

        if profile is not None:
            self.update_profile(profile)

        self.refresh_theme()

    def _init_header(self, parent_layout: QVBoxLayout) -> None:
        text_col = QVBoxLayout()
        text_col.setSpacing(4)

        self._greeting_lbl = QLabel(f"{greeting_for_now()}, {current_username()}", self)
        self._greeting_lbl.setStyleSheet(
            f"color: {current_theme().text};"
            f"font-size: {ThemeFonts.SIZE_HERO}px;"
            "font-weight: 700;"
            "border: none;"
        )

        self._subtitle_lbl = QLabel(
            "Jump directly to a hardware sector or open the full live monitor.",
            self,
        )
        self._subtitle_lbl.setWordWrap(True)
        self._subtitle_lbl.setStyleSheet(
            f"color: {current_theme().text};"
            f"font-size: {ThemeFonts.SIZE_BODY}px;"
            "border: none;"
        )

        text_col.addWidget(self._greeting_lbl)
        text_col.addWidget(self._subtitle_lbl)
        parent_layout.addLayout(text_col)

    def _init_engine_card(self, parent_layout: QVBoxLayout) -> None:
        self._engine_card = QFrame(self)
        self._engine_card.setObjectName("EngineCard")
        self._engine_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        card_layout = QHBoxLayout(self._engine_card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        self._engine_title = QLabel("● Native Zero-Dependency Engine Active", self._engine_card)
        self._engine_desc = QLabel(
            "Direct Win32, PDH, DXGI & NVML telemetry — full sensors unlocked with zero Admin privileges required.",
            self._engine_card,
        )
        self._engine_desc.setWordWrap(True)

        text_col.addWidget(self._engine_title)
        text_col.addWidget(self._engine_desc)

        card_layout.addLayout(text_col, 1)
        parent_layout.addWidget(self._engine_card)

    def _init_hero_panel(self, parent_layout: QVBoxLayout) -> None:
        self._hero_box = QFrame(self)

        hero_layout = QVBoxLayout(self._hero_box)
        hero_layout.setContentsMargins(32, 24, 32, 24)
        hero_layout.setSpacing(8)

        # Title row: Logo + Title
        title_row = QHBoxLayout()
        title_row.setSpacing(12)

        self._logo_label = QLabel(self._hero_box)
        self._logo_label.setFixedSize(32, 32)
        self._logo_label.setStyleSheet("border: none; background: transparent;")

        pixmap = QPixmap("icon.png")
        if not pixmap.isNull():
            self._logo_label.setPixmap(
                pixmap.scaled(
                    32,
                    32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        self._about_title = QLabel("ABOUT & SYSTEM GUIDE", self._hero_box)

        title_row.addWidget(self._logo_label)
        title_row.addWidget(self._about_title)
        title_row.addStretch()

        hero_layout.addLayout(title_row)
        self._section_headings: list[QLabel] = []
        self._section_bodies: list[QLabel] = []

        def create_section(heading: str, body_html: str) -> QLabel:
            w = QWidget(self._hero_box)
            w.setStyleSheet("border: none; background: transparent;")
            l = QVBoxLayout(w)
            l.setContentsMargins(0, 6, 0, 6)
            l.setSpacing(4)

            h = QLabel(heading, w)
            self._section_headings.append(h)

            t = QLabel(body_html, w)
            t.setWordWrap(True)
            t.setOpenExternalLinks(True)
            self._section_bodies.append(t)

            l.addWidget(h)
            l.addWidget(t)
            hero_layout.addWidget(w)
            return t

        create_section(
            "📊 How to Read the Graphs",
            "Graphs display a rolling 60-second telemetry window. The X-Axis shows negative time "
            "(e.g., -30s means '30 seconds ago'), while 0s represents real-time 'Right Now'."
        )
        create_section(
            "🔒 What does 'Firmware Limitation' mean?",
            "When a metric shows <b>Firmware Limitation</b>, your motherboard, Embedded Controller (EC), "
            "or GPU firmware does not expose that sensor to standard OS APIs (common on iGPUs and laptop fans)."
        )
        create_section(
            "⚠️ Hardware & Platform Notes",
            "• <b>Hybrid GPU & Eco Mode</b>: Discrete GPUs powered off to save battery auto-appear within 3s when woken.<br>"
            "• <b>Wi-Fi SSID & Signal</b>: Windows 11 requires Location Services enabled to expose connected SSID names.<br>"
            "• <b>CPU Thermals</b>: Polled natively via ACPI thermal zones with zero kernel drivers or UAC prompts."
        )
        create_section(
            "⚡ Engine v1.2 Highlights",
            "• <b>Zero-Dependency Core</b>: Pure ctypes Win32, PDH, SetupAPI, DXGI, WLAN & NVML bindings.<br>"
            "• <b>Full Subsystem Coverage</b>: Live Turbo clocks, battery wattage/wear, multi-drive I/O & ICMP ping/jitter."
        )
        self._dev_body = create_section("👨‍💻 Developer", "")

        hero_layout.addStretch()

        self._wave = AmbientWaveWidget(self._hero_box)
        hero_layout.addWidget(self._wave)

        parent_layout.addWidget(self._hero_box)

    def refresh_theme(self) -> None:
        """Updates all QSS dynamically when the theme changes."""
        theme = current_theme()

        # 1. Header Text
        self._greeting_lbl.setStyleSheet(
            f"color: {theme.text};"
            f"font-size: {ThemeFonts.SIZE_HERO}px;"
            "font-weight: 700;"
            "border: none;"
        )
        self._subtitle_lbl.setStyleSheet(
            f"color: {theme.text};"
            f"font-size: {ThemeFonts.SIZE_BODY}px;"
            "border: none;"
        )

        # 2. Native Engine Status Card
        self._engine_card.setStyleSheet(
            f"QFrame#EngineCard {{ background-color: {theme.surface};"
            f"border: 1px solid {theme.highlight}; border-radius: 8px; }}"
        )
        self._engine_title.setStyleSheet(
            f"color: {theme.highlight};"
            f"font-size: {ThemeFonts.SIZE_BODY}px;"
            "font-weight: 700;"
            "border: none;"
        )
        self._engine_desc.setStyleSheet(
            f"color: {theme.text};"
            f"font-size: {ThemeFonts.SIZE_CAPTION}px;"
            "border: none;"
        )

        # 3. Hero Panel & Guide Sections
        self._hero_box.setStyleSheet(
            f"""
            QFrame {{
                background-color: {theme.surface};
                border: 1px solid {theme.border};
                border-radius: 12px;
            }}
            """
        )
        self._about_title.setStyleSheet(
            f"""
            color: {theme.highlight};
            font-family: {ThemeFonts.FAMILY_MONO};
            font-size: 18px;
            font-weight: 900;
            letter-spacing: 2px;
            border: none;
            """
        )

        for h in self._section_headings:
            h.setStyleSheet(
                f"color: {theme.highlight}; font-size: 15px; font-weight: 700; border: none;"
            )

        for t in self._section_bodies:
            t.setStyleSheet(
                f"color: {theme.text}; font-size: 14px; line-height: 1.5; border: none;"
            )

        link_style = f"style='color: {theme.highlight}; text-decoration: none; font-weight: bold;'"
        self._dev_body.setText(
            f"Created by <b>Tharana Nimsara</b><br>"
            f"<a href='https://github.com' {link_style}>GitHub</a> &nbsp;|&nbsp; "
            f"<a href='http://vercel.app' {link_style}>Website</a>"
        )

        # 4. Ambient Wave
        if hasattr(self, "_wave"):
            self._wave.update()

    def update_profile(self, profile: SystemProfile) -> None:
        """Updates personalized greeting and device summary."""
        device_word = profile.device_type.label.split()[0].lower()
        if device_word == "unknown":
            device_word = "system"

        username = profile.username or current_username()
        self._greeting_lbl.setText(f"{greeting_for_now()}, {username}")
        self._subtitle_lbl.setText(
            f"Your {device_word} is ready — jump into a live sector "
            f"or open the full monitor."
        )
