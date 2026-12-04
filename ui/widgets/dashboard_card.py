from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.personalization import current_theme
from ui.theme import StyleSheets, ThemeFonts


class DashboardCard(QFrame):
    """Interactive telemetry summary card with status pill, mode toggle, hero readout, and sub-stats."""

    clicked = Signal(str)
    toggle_clicked = Signal()

    def __init__(self, title: str, rows: list[str], page_id: str | None = None, parent=None):
        super().__init__(parent)
        self._page_id = page_id or title.lower()
        self._badge_text = "ONLINE"
        self._badge_color: str | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(22, 18, 22, 18)
        main_layout.setSpacing(10)

        # 1. Header Row
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        self._title_label = QLabel(title.upper(), self)
        self._toggle_btn = QPushButton("iGPU ⇄ dGPU", self)
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.setVisible(False)
        self._toggle_btn.clicked.connect(self.toggle_clicked.emit)

        self._badge_label = QLabel(self._badge_text, self)
        self._arrow_label = QLabel("↗", self)

        header_layout.addWidget(self._title_label)
        header_layout.addStretch()
        header_layout.addWidget(self._toggle_btn)
        header_layout.addWidget(self._badge_label)
        header_layout.addWidget(self._arrow_label)
        main_layout.addLayout(header_layout)

        # 2. Hero Readout
        self._hero_label = QLabel("--", self)
        main_layout.addWidget(self._hero_label)

        # 3. Progress Bar
        self._progress_bar = QProgressBar(self)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(6)
        self._progress_bar.setVisible(False)
        main_layout.addWidget(self._progress_bar)

        main_layout.addStretch(1)

        # 4. Hairline Divider
        self._divider = QFrame(self)
        self._divider.setFixedHeight(1)
        main_layout.addWidget(self._divider)

        # 5. Sub-Stats (supports dynamic key renaming)
        self._key_labels: dict[str, QLabel] = {}
        self._rows: dict[str, QLabel] = {}
        for key in rows:
            row_widget = QWidget(self)
            row_widget.setStyleSheet("background: transparent;")
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 2, 0, 2)

            k_lbl = QLabel(key.upper(), row_widget)
            v_lbl = QLabel("--", row_widget)
            v_lbl.setWordWrap(True)
            v_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            row_layout.addWidget(k_lbl)
            row_layout.addStretch()
            row_layout.addWidget(v_lbl)

            main_layout.addWidget(row_widget)
            self._key_labels[key] = k_lbl
            self._rows[key] = v_lbl

        self.refresh_theme()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._page_id:
            self.clicked.emit(self._page_id)
        super().mousePressEvent(event)

    def set_toggle(self, visible: bool, text: str = "iGPU ⇄ dGPU") -> None:
        self._toggle_btn.setVisible(visible)
        if visible:
            self._toggle_btn.setText(text)
            theme = current_theme()
            self._toggle_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {theme.bg};
                    color: {theme.highlight};
                    border: 1px solid {theme.highlight};
                    border-radius: 6px;
                    padding: 2px 8px;
                    font-family: {ThemeFonts.FAMILY_MONO};
                    font-size: 11px;
                    font-weight: 700;
                }}
                QPushButton:hover {{
                    background-color: {theme.highlight};
                    color: {theme.bg};
                }}
            """)

    def set_badge(self, text: str, color: str | None = None):
        self._badge_text = text.upper()
        self._badge_color = color
        self._badge_label.setText(self._badge_text)
        theme = current_theme()
        accent = color if color else theme.highlight
        self._badge_label.setStyleSheet(StyleSheets.badge_style(theme.bg, accent))

    def set_hero(self, value: str, progress_pct: float | None = None, color: str | None = None):
        theme = current_theme()
        self._hero_label.setText(value)
        text_color = color if color else theme.text
        self._hero_label.setStyleSheet(
            f"color: {text_color};"
            f"font-family: {ThemeFonts.FAMILY_MONO};"
            "font-size: 32px; font-weight: 800; letter-spacing: -0.5px; border: none;"
        )

        if progress_pct is not None:
            self._progress_bar.setVisible(True)
            self._progress_bar.setValue(int(progress_pct))
            bar_color = color if color else theme.highlight
            self._progress_bar.setStyleSheet(f"""
                QProgressBar {{ background-color: {theme.bg}; border: none; border-radius: 3px; }}
                QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 3px; }}
            """)
        else:
            self._progress_bar.setVisible(False)

    def update_row(
        self,
        key: str,
        value: str,
        color: str | None = None,
        label_override: str | None = None,
    ):
        lbl = self._rows.get(key)
        k_lbl = self._key_labels.get(key)
        if k_lbl is not None:
            k_lbl.setText((label_override or key).upper())
        if lbl:
            theme = current_theme()
            lbl.setText(value)
            text_color = color if color else theme.text
            lbl.setStyleSheet(
                f"color: {text_color};"
                f"font-family: {ThemeFonts.FAMILY_MONO};"
                "font-size: 15px; font-weight: 700; border: none;"
            )

    def refresh_theme(self) -> None:
        theme = current_theme()
        self.setStyleSheet(f"""
            DashboardCard {{
                background-color: {theme.surface};
                border: 1px solid {theme.border};
                border-top: 3px solid {theme.highlight};
                border-radius: 12px;
            }}
            DashboardCard:hover {{
                background-color: {theme.border};
                border: 1px solid {theme.highlight};
                border-top: 3px solid {theme.highlight};
            }}
        """)
        self._title_label.setStyleSheet(
            f"color: {theme.highlight};"
            f"font-size: {ThemeFonts.SIZE_TITLE}px;"
            "font-weight: 800;"
            "letter-spacing: 1.2px;"
            "border: none;"
        )
        self._arrow_label.setStyleSheet(
            f"color: {theme.highlight};"
            "font-size: 16px; font-weight: 700; border: none;"
        )
        self.set_badge(self._badge_text, self._badge_color)
        if self._toggle_btn.isVisible():
            self.set_toggle(True, self._toggle_btn.text())
        self._divider.setStyleSheet(f"background-color: {theme.border}; border: none;")

        for k_lbl in self._key_labels.values():
            k_lbl.setStyleSheet(
                f"color: {theme.text};"
                "opacity: 0.65;"
                "font-size: 15px; font-weight: 700; letter-spacing: 0.8px; border: none;"
            )
