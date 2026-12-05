from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.data.network_worker import NetworkWorker, NetworkWorkerSnapshot
from ui.personalization import current_theme
from ui.theme import ThemeFonts
from ui.widgets.live_graph import LiveGraph
from ui.widgets.stat_card import StatCard


class NetworkPage(QWidget):
    location_denied = Signal()
    def __init__(self, parent=None):
        super().__init__(parent)
        self._location_prompted = False

        # Outer layout holds a borderless scroll area for smaller screens
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        outer_layout.addWidget(scroll)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        scroll.setWidget(container)

        self._layout = QVBoxLayout(container)
        self._layout.setContentsMargins(32, 24, 32, 24)
        self._layout.setSpacing(16)

        # 0. Header / Adapter Selector
        self._header_layout = QHBoxLayout()
        self._header_layout.setSpacing(12)

        self._adapter_label = QLabel("ADAPTER", self)
        self._adapter_combo = QComboBox(self)
        self._adapter_combo.setMinimumWidth(220)
        self._adapter_combo.addItem("Auto (Active)", userData=None)
        self._adapter_combo.currentIndexChanged.connect(self._on_adapter_changed)

        self._header_layout.addWidget(self._adapter_label)
        self._header_layout.addWidget(self._adapter_combo)
        self._header_layout.addStretch()
        self._layout.addLayout(self._header_layout)

        # 1. Graphs
        self._graph_layout = QHBoxLayout()
        self._graph_layout.setSpacing(20)

        self._down_graph = LiveGraph("Download Speed", "Speed (Mbps)", (0, 10))
        self._up_graph = LiveGraph("Upload Speed", "Speed (Mbps)", (0, 10))

        self._graph_layout.addWidget(self._down_graph)
        self._graph_layout.addWidget(self._up_graph)

        self._down_graph.setMinimumHeight(160)
        self._up_graph.setMinimumHeight(160)

        # 2. Stat Cards (2x2 Grid — includes reserved IP/MAC slots)
        self._stats_grid = QGridLayout()
        self._stats_grid.setSpacing(16)

        self._info_card = StatCard(
            "Connection",
            ["Interface", "Status", "SSID", "Signal Strength", "Device IP", "Device MAC", "Router IP", "Router MAC"],
        )
        self._traffic_card = StatCard(
            "Live Traffic",
            ["Download", "Upload", "RX / TX Data", "Total Data"],
        )
        self._quality_card = StatCard(
            "Link Quality",
            ["Latency", "Jitter", "Packet Loss", "Packets (RX / TX)"],
        )
        self._health_card = StatCard(
            "Interface Health",
            ["RX Errors", "TX Errors", "RX Drops", "TX Drops"],
        )

        # Hide reserved IP/MAC rows until their collector emits values
        for reserved_key in ("SSID", "Device IP", "Device MAC", "Router IP", "Router MAC"):
            self._info_card.set_row_visible(reserved_key, False)

        self._stats_grid.addWidget(self._info_card, 0, 0)
        self._stats_grid.addWidget(self._traffic_card, 0, 1)
        self._stats_grid.addWidget(self._quality_card, 1, 0)
        self._stats_grid.addWidget(self._health_card, 1, 1)

        # Give the 6-row Connection card row proportionally more vertical space than the 4-row bottom cards
        self._stats_grid.setRowStretch(0, 3)
        self._stats_grid.setRowStretch(1, 2)

        self._layout.addLayout(self._graph_layout, stretch=4)
        self._layout.addLayout(self._stats_grid, stretch=2)

        # 3. Data & Threading
        self._down_data: list[float] = []
        self._up_data: list[float] = []
        self._latest_snapshot: NetworkWorkerSnapshot | None = None
        self._known_interfaces: list[str] = []

        self.thread = QThread()
        self.worker = NetworkWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.work)
        self.worker.finished.connect(self.thread.quit)

        self.graph_timer = QTimer()
        self.graph_timer.timeout.connect(self.update_graphs)

        self.card_timer = QTimer()
        self.card_timer.timeout.connect(self.update_cards)

        self._style_header()

    def _style_header(self):
        theme = current_theme()
        self._adapter_label.setStyleSheet(
            f"color: {theme.highlight};"
            f"font-size: {ThemeFonts.SIZE_BODY}px;"
            "font-weight: 800;"
            "letter-spacing: 1px;"
            "border: none;"
        )
        self._adapter_combo.setStyleSheet(f"""
            QComboBox {{
                background-color: {theme.surface};
                color: {theme.text};
                border: 1px solid {theme.border};
                border-radius: 8px;
                padding: 6px 12px;
                font-family: {ThemeFonts.FAMILY_MONO};
                font-size: {ThemeFonts.SIZE_BODY}px;
                font-weight: 700;
            }}
            QComboBox:hover {{
                border: 1px solid {theme.highlight};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {theme.surface};
                color: {theme.text};
                border: 1px solid {theme.highlight};
                selection-background-color: {theme.highlight};
                selection-color: {theme.bg};
            }}
        """)

    def _on_adapter_changed(self):
        self._down_data.clear()
        self._up_data.clear()
        self._down_graph.set_data([0.0])
        self._up_graph.set_data([0.0])
        self._latest_snapshot = None

    def _sync_combo_items(self, batch: list[NetworkWorkerSnapshot]):
        names = [s.interface for s in batch if s.interface]
        if names == self._known_interfaces:
            return
        self._known_interfaces = names
        current_selection = self._adapter_combo.currentData()

        self._adapter_combo.blockSignals(True)
        self._adapter_combo.clear()
        self._adapter_combo.addItem("Auto (Active)", userData=None)
        for name in names:
            label = "Wi-Fi" if "wi-fi" in name.lower() else name
            self._adapter_combo.addItem(label, userData=name)

        idx = self._adapter_combo.findData(current_selection)
        self._adapter_combo.setCurrentIndex(max(idx, 0))
        self._adapter_combo.blockSignals(False)

    def _select_snapshot(self, batch: list[NetworkWorkerSnapshot]) -> NetworkWorkerSnapshot | None:
        if not batch:
            return None
        selected_iface = self._adapter_combo.currentData()
        if selected_iface:
            for item in batch:
                if item.interface == selected_iface:
                    return item
        connected = [n for n in batch if n.status == "CONNECTED"]
        if connected:
            return max(connected, key=lambda x: (x.download_bps or 0) + (x.upload_bps or 0))
        return batch[0]

    def update_graphs(self):
        pending_batches = self.worker.drain_pending_snapshots()
        if not pending_batches:
            return

        self._sync_combo_items(pending_batches[-1])

        for batch in pending_batches:
            snap = self._select_snapshot(batch)
            if not snap:
                continue
            self._latest_snapshot = snap

            down_mbps = (snap.download_bps / 1_000_000) if snap.download_bps else 0.0
            up_mbps = (snap.upload_bps / 1_000_000) if snap.upload_bps else 0.0

            self._down_data.append(down_mbps)
            self._up_data.append(up_mbps)

        self._down_data = self._down_data[-600:]
        self._up_data = self._up_data[-600:]

        max_down = max(self._down_data) if self._down_data else 0.0
        max_up = max(self._up_data) if self._up_data else 0.0

        self._down_graph.setYRange(0, max(10.0, max_down * 1.2), padding=0)
        self._up_graph.setYRange(0, max(10.0, max_up * 1.2), padding=0)

        self._down_graph.set_data(self._down_data)
        self._up_graph.set_data(self._up_data)

    def update_cards(self):
        latest = self._latest_snapshot
        if not latest:
            return

        if latest.location_denied and not self._location_prompted:
            self._location_prompted = True
            self.location_denied.emit()

        # --- Card 1: Connection (+ auto-showing IP/MAC slots when populated) ---
        if latest.interface:
            iface = "Wi-Fi" if "wi-fi" in latest.interface.lower() else latest.interface
            self._info_card.update_row("Interface", iface)
        else:
            self._info_card.update_row("Interface", "Offline")

        if latest.status:
            color = "#00ff00" if latest.status == "CONNECTED" else "#ff4444"
            self._info_card.update_row("Status", latest.status, color)
        else:
            self._info_card.update_row("Status", "--")

        if latest.location_denied:
            self.location_denied.emit()

        for key, val in (
            ("SSID", latest.ssid),
            ("Signal Strength", f"{latest.signal_strength}%" if latest.signal_strength is not None else None),
            ("Device IP", latest.device_ip),
            ("Device MAC", latest.device_mac),
            ("Router IP", latest.router_ip),
            ("Router MAC", latest.router_mac),
        ):
            self._info_card.set_row_visible(key, val is not None)
            if val is not None:
                self._info_card.update_row(key, val)

        # --- Card 2: Live Traffic ---
        self._traffic_card.update_row("Download", self._format_bits(latest.download_bps))
        self._traffic_card.update_row("Upload", self._format_bits(latest.upload_bps))

        has_rx_tx = latest.rx_bytes is not None or latest.tx_bytes is not None
        self._traffic_card.set_row_visible("RX / TX Data", has_rx_tx)
        if has_rx_tx:
            rx_tx = f"{self._format_bytes(latest.rx_bytes)} / {self._format_bytes(latest.tx_bytes)}"
            self._traffic_card.update_row("RX / TX Data", rx_tx)

        self._traffic_card.update_row(
            "Total Data",
            self._format_bytes(latest.total_bytes) if latest.total_bytes is not None else "--",
        )

        # --- Card 3: Link Quality (auto-hides None rows on Linux / DOWN adapters) ---
        self._quality_card.set_row_visible("Latency", latest.latency_ms is not None)
        if latest.latency_ms is not None:
            lat_color = (
                "#00ff00" if latest.latency_ms < 60
                else ("#ffaa00" if latest.latency_ms < 150 else "#ff4444")
            )
            self._quality_card.update_row("Latency", f"{latest.latency_ms:.1f} ms", lat_color)

        self._quality_card.set_row_visible("Jitter", latest.jitter_ms is not None)
        if latest.jitter_ms is not None:
            jit_color = (
                "#00ff00" if latest.jitter_ms < 20
                else ("#ffaa00" if latest.jitter_ms < 50 else "#ff4444")
            )
            self._quality_card.update_row("Jitter", f"{latest.jitter_ms:.1f} ms", jit_color)

        self._quality_card.set_row_visible("Packet Loss", latest.packet_loss_pct is not None)
        if latest.packet_loss_pct is not None:
            loss_color = (
                "#00ff00" if latest.packet_loss_pct == 0
                else ("#ffaa00" if latest.packet_loss_pct < 5 else "#ff4444")
            )
            self._quality_card.update_row("Packet Loss", f"{latest.packet_loss_pct:.1f}%", loss_color)

        has_pkts = latest.rx_packets is not None or latest.tx_packets is not None
        self._quality_card.set_row_visible("Packets (RX / TX)", has_pkts)
        if has_pkts:
            pkts = f"{(latest.rx_packets or 0):,} / {(latest.tx_packets or 0):,}"
            self._quality_card.update_row("Packets (RX / TX)", pkts)

        # Hide the entire Link Quality card if none of its 4 metrics are available
        has_any_quality = any(
            v is not None
            for v in (latest.latency_ms, latest.jitter_ms, latest.packet_loss_pct, latest.rx_packets, latest.tx_packets)
        )
        self._quality_card.setVisible(has_any_quality)

        # --- Card 4: Interface Health ---
        def err_str(val): return str(val) if val is not None else "0"
        def err_color(val): return "#ff4444" if val and val > 0 else "#00ff00"

        self._health_card.update_row("RX Errors", err_str(latest.rx_errors), err_color(latest.rx_errors))
        self._health_card.update_row("TX Errors", err_str(latest.tx_errors), err_color(latest.tx_errors))
        self._health_card.update_row("RX Drops", err_str(latest.rx_drops), err_color(latest.rx_drops))
        self._health_card.update_row("TX Drops", err_str(latest.tx_drops), err_color(latest.tx_drops))

    def _format_bits(self, bits_per_sec: float | None) -> str:
        if bits_per_sec is None or bits_per_sec == 0:
            return "0 bps"
        if bits_per_sec < 1_000:
            return f"{bits_per_sec:.0f} bps"
        elif bits_per_sec < 1_000_000:
            return f"{bits_per_sec / 1_000:.1f} Kbps"
        elif bits_per_sec < 1_000_000_000:
            return f"{bits_per_sec / 1_000_000:.1f} Mbps"
        else:
            return f"{bits_per_sec / 1_000_000_000:.2f} Gbps"

    def _format_bytes(self, total_bytes: float | None) -> str:
        if total_bytes is None or total_bytes == 0:
            return "0 B"
        if total_bytes < 1024**2:
            return f"{total_bytes / 1024:.1f} KB"
        elif total_bytes < 1024**3:
            return f"{total_bytes / (1024**2):.1f} MB"
        else:
            return f"{total_bytes / (1024**3):.2f} GB"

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
            self.worker.shutdown()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait(2000)
        super().closeEvent(event)

    def refresh_theme(self):
        self._style_header()
        self._down_graph.refresh_theme()
        self._up_graph.refresh_theme()
        self._info_card.refresh_theme()
        self._traffic_card.refresh_theme()
        self._quality_card.refresh_theme()
        self._health_card.refresh_theme()
