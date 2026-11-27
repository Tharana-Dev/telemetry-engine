from PySide6.QtCore import QThread, QTimer, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.data.disk_worker import DiskWorker
from ui.models.worker_return_models import DiskWorkerSnapshot
from ui.personalization import current_theme
from ui.theme import ThemeFonts
from ui.widgets.stat_card import StatCard
from ui.widgets.live_graph import LiveGraph


class DiskPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(32, 32, 32, 32)
        self._layout.setSpacing(20)

        # 0. Header / Drive Selector Bar
        self._header_layout = QHBoxLayout()
        self._header_layout.addStretch()

        self._drive_label = QLabel("DRIVE")
        self._drive_combo = QComboBox()
        self._drive_combo.setMinimumWidth(110)
        self._drive_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self._drive_combo.currentTextChanged.connect(self._on_drive_changed)

        self._header_layout.addWidget(self._drive_label)
        self._header_layout.addWidget(self._drive_combo)
        self._layout.addLayout(self._header_layout)

        # 1. Graphs
        self._graph_layout = QHBoxLayout()
        self._graph_layout.setSpacing(20)

        self._read_graph = LiveGraph("Disk Read Speed", "Speed (MB/s)", (0, 10))
        self._write_graph = LiveGraph("Disk Write Speed", "Speed (MB/s)", (0, 10))

        self._graph_layout.addWidget(self._read_graph)
        self._graph_layout.addWidget(self._write_graph)

        # 2. Stat Cards
        self._stats_layout = QHBoxLayout()
        self._stats_layout.setSpacing(20)

        self._space_card = StatCard("Storage Space", ["Device", "Total", "Used", "Free"])
        self._io_card = StatCard("Live I/O", ["Read", "Write", "Usage %"])

        self._stats_layout.addWidget(self._space_card)
        self._stats_layout.addWidget(self._io_card)

        self._layout.addLayout(self._graph_layout, stretch=3)
        self._layout.addLayout(self._stats_layout, stretch=1)

        # 3. Per-Drive Data & Threading (600 samples @ 10 Hz = 60s)
        self._selected_drive: str | None = None
        self._read_history: dict[str, list[float]] = {}
        self._write_history: dict[str, list[float]] = {}
        self._latest_snapshots: dict[str, DiskWorkerSnapshot] = {}

        self.thread = QThread()
        self.worker = DiskWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.work)
        self.worker.finished.connect(self.thread.quit)

        # Dual Timers
        self.graph_timer = QTimer()
        self.graph_timer.timeout.connect(self.update_graphs)

        self.card_timer = QTimer()
        self.card_timer.timeout.connect(self.update_cards)

        self._style_header()

    def _style_header(self):
        theme = current_theme()
        self._drive_label.setStyleSheet(
            f"color: {theme.highlight};"
            f"font-size: {ThemeFonts.SIZE_BODY}px;"
            "font-weight: 800;"
            "letter-spacing: 1px;"
            "border: none;"
        )

        self._drive_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {theme.surface};
                color: {theme.text};
                font-family: {ThemeFonts.FAMILY_MONO};
                font-size: {ThemeFonts.SIZE_BODY}px;
                font-weight: 700;
                border: 1px solid {theme.border};
                border-radius: 8px;
                padding: 6px 28px 6px 12px;
            }}
            QComboBox:hover, QComboBox:focus {{
                border: 1px solid {theme.highlight};
            }}
            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border-left: 1px solid {theme.border};
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
            }}
            QComboBox::down-arrow {{
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid {theme.highlight};
                width: 0px;
                height: 0px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {theme.surface};
                color: {theme.text};
                font-family: {ThemeFonts.FAMILY_MONO};
                font-size: {ThemeFonts.SIZE_BODY}px;
                font-weight: 700;
                border: 1px solid {theme.border};
                border-radius: 8px;
                selection-background-color: {theme.bg};
                selection-color: {theme.highlight};
                outline: 0px;
                padding: 4px;
            }}
            QComboBox QAbstractItemView::item {{
                padding: 6px 10px;
                border-radius: 4px;
            }}
        """)
    def _sync_drive_combo(self, drives: list[str]):
        existing = [self._drive_combo.itemText(i) for i in range(self._drive_combo.count())]
        if existing == drives:
            return

        current = self._drive_combo.currentText()
        self._drive_combo.blockSignals(True)
        self._drive_combo.clear()
        self._drive_combo.addItems(drives)

        if current in drives:
            self._drive_combo.setCurrentText(current)
        elif drives:
            self._drive_combo.setCurrentIndex(0)

        self._selected_drive = self._drive_combo.currentText() or None
        self._drive_combo.blockSignals(False)

    def _on_drive_changed(self, drive: str):
        if not drive:
            return
        self._selected_drive = drive
        self._render_selected_graphs()
        self.update_cards()

    def _render_selected_graphs(self):
        if not self._selected_drive:
            return

        read_data = self._read_history.get(self._selected_drive, [])
        write_data = self._write_history.get(self._selected_drive, [])

        max_read = max(read_data) if read_data else 0.0
        max_write = max(write_data) if write_data else 0.0

        self._read_graph.setYRange(0, max(10.0, max_read * 1.2), padding=0)
        self._write_graph.setYRange(0, max(10.0, max_write * 1.2), padding=0)

        self._read_graph.set_data(read_data)
        self._write_graph.set_data(write_data)

    def update_graphs(self):
        pending = self.worker.drain_pending_snapshots()
        if not pending:
            return

        for per_drive_map in pending:
            for drive, snap in per_drive_map.items():
                self._latest_snapshots[drive] = snap

                read_mb = (snap.read_bps / (1024**2)) if snap.read_bps else 0.0
                write_mb = (snap.write_bps / (1024**2)) if snap.write_bps else 0.0

                r_list = self._read_history.setdefault(drive, [])
                w_list = self._write_history.setdefault(drive, [])

                r_list.append(read_mb)
                w_list.append(write_mb)

                if len(r_list) > 600:
                    del r_list[:-600]
                if len(w_list) > 600:
                    del w_list[:-600]

        active_drives = list(pending[-1].keys())
        self._sync_drive_combo(active_drives)
        self._render_selected_graphs()

    def update_cards(self):
        if not self._selected_drive:
            return

        snap = self._latest_snapshots.get(self._selected_drive)
        if not snap:
            return

        # --- Space Card ---
        self._space_card.update_row("Device", snap.device if snap.device else self._selected_drive)

        if snap.total_bytes is not None:
            self._space_card.update_row("Total", f"{snap.total_bytes / (1024**3):.1f} GB")
        else:
            self._space_card.update_row("Total", "N/A")

        if snap.used_bytes is not None:
            self._space_card.update_row("Used", f"{snap.used_bytes / (1024**3):.1f} GB")
        else:
            self._space_card.update_row("Used", "N/A")

        if snap.free_bytes is not None:
            self._space_card.update_row("Free", f"{snap.free_bytes / (1024**3):.1f} GB")
        else:
            self._space_card.update_row("Free", "N/A")

        # --- I/O Card (1-second rolling average over the last 10 x 100ms samples) ---
        recent_read_mb = self._read_history.get(self._selected_drive, [])[-10:]
        recent_write_mb = self._write_history.get(self._selected_drive, [])[-10:]

        avg_read_bps = (sum(recent_read_mb) / len(recent_read_mb)) * (1024**2) if recent_read_mb else 0.0
        avg_write_bps = (sum(recent_write_mb) / len(recent_write_mb)) * (1024**2) if recent_write_mb else 0.0

        self._io_card.update_row("Read", self._format_speed(avg_read_bps))
        self._io_card.update_row("Write", self._format_speed(avg_write_bps))

        if snap.percent is not None:
            color = "#ff4444" if snap.percent > 90 else None
            self._io_card.update_row("Usage %", f"{snap.percent:.1f}%", color)
        else:
            self._io_card.update_row("Usage %", "N/A")

    def _format_speed(self, bytes_per_sec: float | None) -> str:
        if not bytes_per_sec:
            return "0 B/s"
        if bytes_per_sec < 1024:
            return f"{bytes_per_sec:.0f} B/s"
        elif bytes_per_sec < 1024**2:
            return f"{bytes_per_sec / 1024:.1f} KB/s"
        elif bytes_per_sec < 1024**3:
            return f"{bytes_per_sec / (1024**2):.1f} MB/s"
        else:
            return f"{bytes_per_sec / (1024**3):.2f} GB/s"

    # --- Lifecycle ---
    def showEvent(self, event):
        super().showEvent(event)
        if not self.thread.isRunning():
            self.worker._stop_event.clear()
            self.thread.start()
            self.graph_timer.start(30)
            self.card_timer.start(1000)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.window().isMinimized():
            return
        self.graph_timer.stop()
        self.card_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait()

    def closeEvent(self, event: QCloseEvent):
        self.graph_timer.stop()
        self.card_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.wait(2000)
        super().closeEvent(event)

    def refresh_theme(self):
        self._style_header()
        self._read_graph.refresh_theme()
        self._write_graph.refresh_theme()
        self._space_card.refresh_theme()
        self._io_card.refresh_theme()
