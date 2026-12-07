from PySide6.QtCore import Qt, QThread, QTimer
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

from engine.models import GpuInfo
from ui.data.gpu_worker import GpuWorker, GpuWorkerSnapshot
from ui.theme import ThemeColors, ThemeFonts
from ui.widgets.live_graph import LiveGraph
from ui.widgets.stat_card import StatCard

FIRMWARE_NA = "Firmware Limitation"

def _gpu_key(gpu: GpuInfo, fallback_idx: int) -> str:
    idx = gpu.index if gpu.index is not None else fallback_idx
    return f"{idx}:{gpu.name or 'GPU'}"


def _format_mb(mb: float | None) -> str:
    if mb is None:
        return FIRMWARE_NA
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.0f} MB"


class GpuPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # Outer layout holding the 2-axis QScrollArea
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        outer_layout.addWidget(self._scroll_area)

        # Scrollable content container
        self._content_widget = QWidget(self._scroll_area)
        self._content_widget.setObjectName("GpuScrollContent")
        self._content_widget.setMinimumWidth(860)
        self._scroll_area.setWidget(self._content_widget)

        self._layout = QVBoxLayout(self._content_widget)
        self._layout.setContentsMargins(24, 24, 24, 24)
        self._layout.setSpacing(16)

        # 1. Header with GPU Selector (auto-shown when > 1 GPU)
        self._header_layout = QHBoxLayout()
        self._header_layout.setSpacing(12)

        self._title_label = QLabel("GPU Telemetry", self._content_widget)
        self._header_layout.addWidget(self._title_label)
        self._header_layout.addStretch()

        self._gpu_selector_label = QLabel("Adapter:", self._content_widget)
        self._gpu_selector = QComboBox(self._content_widget)
        self._gpu_selector.setMinimumWidth(260)
        self._gpu_selector.setCursor(Qt.CursorShape.PointingHandCursor)
        self._gpu_selector.currentIndexChanged.connect(self._on_gpu_selected)

        self._gpu_selector_label.setVisible(False)
        self._gpu_selector.setVisible(False)

        self._header_layout.addWidget(self._gpu_selector_label)
        self._header_layout.addWidget(self._gpu_selector)
        self._layout.addLayout(self._header_layout)

        # 2. Live Graphs (60s window @ 4 Hz = 240 samples)
        self._graph_layout = QHBoxLayout()
        self._graph_layout.setSpacing(16)

        self._temp_graph = LiveGraph("GPU Temperature", "Temp (°C)", (30, 100))
        self._util_graph = LiveGraph("GPU Utilization", "Usage (%)", (0, 100))
        self._temp_graph.setMinimumSize(380, 190)
        self._util_graph.setMinimumSize(380, 190)

        self._graph_layout.addWidget(self._temp_graph)
        self._graph_layout.addWidget(self._util_graph)
        self._layout.addLayout(self._graph_layout, stretch=3)

        # 3. Separated Static & Dynamic Stat Cards
        self._cards_grid = QGridLayout()
        self._cards_grid.setContentsMargins(0, 0, 0, 0)
        self._cards_grid.setSpacing(16)

        self._static_card = StatCard(
            "Device Specifications",
            ["Adapter", "Vendor", "Type", "Dedicated VRAM", "Power State"],
        )
        self._telemetry_card = StatCard(
            "Live Telemetry",
            ["Temperature", "Utilization", "3D / Video", "Core / Mem", "Power Draw", "Fan Speed"],
        )
        self._memory_card = StatCard(
            "Memory Allocation",
            ["Dedicated Used", "Dedicated Free", "Shared Mem"],
        )

        for card in (self._static_card, self._telemetry_card, self._memory_card):
            card.setMinimumWidth(260)

        self._cards_grid.addWidget(self._static_card, 0, 0)
        self._cards_grid.addWidget(self._telemetry_card, 0, 1)
        self._cards_grid.addWidget(self._memory_card, 0, 2)

        for col in range(3):
            self._cards_grid.setColumnStretch(col, 1)

        self._layout.addLayout(self._cards_grid, stretch=2)

        # 4. Per-GPU Rolling History & State
        self._temp_history: dict[str, list[float]] = {}
        self._util_history: dict[str, list[float]] = {}
        self._known_gpu_keys: list[str] = []
        self._selected_gpu_key: str | None = None
        self._rendered_static_key: str | None = None
        self._rendered_eco_state: bool | None = None
        self._latest_snapshot: GpuWorkerSnapshot | None = None

        # 5. Worker & Timers
        self.thread = QThread()
        self.worker = GpuWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.work)
        self.worker.finished.connect(self.thread.quit)

        self.graph_timer = QTimer(self)
        self.graph_timer.timeout.connect(self.update_graphs)

        self.card_timer = QTimer(self)
        self.card_timer.timeout.connect(self.update_cards)

        self._style_header()

    # --- Styling ---
    def _style_header(self):
        c = ThemeColors
        f = ThemeFonts
        self._scroll_area.setStyleSheet(f"QScrollArea {{ background-color: {c.BG_BASE}; border: none; }}")
        self._content_widget.setStyleSheet(f"QWidget#GpuScrollContent {{ background-color: {c.BG_BASE}; }}")
        self._title_label.setStyleSheet(
            f"background-color: transparent; color: {c.TEXT_PRIMARY}; "
            f"font-family: {f.FAMILY_UI}; font-size: {f.SIZE_TITLE}px; font-weight: 700;"
        )
        self._gpu_selector_label.setStyleSheet(
            f"background-color: transparent; color: {c.TEXT_SECONDARY}; "
            f"font-family: {f.FAMILY_UI}; font-size: {f.SIZE_CAPTION}px; font-weight: 600;"
        )
        self._gpu_selector.setStyleSheet(
            f"""
            QComboBox {{
                background-color: {c.BG_SURFACE};
                color: {c.TEXT_PRIMARY};
                border: 1px solid {c.BORDER_SUBTLE};
                border-radius: 8px;
                padding: 6px 12px;
                font-family: {f.FAMILY_UI};
                font-size: {f.SIZE_CAPTION}px;
                font-weight: 600;
            }}
            QComboBox:hover {{
                border: 1px solid {c.ACCENT_PRIMARY};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {c.BG_SURFACE};
                color: {c.TEXT_PRIMARY};
                border: 1px solid {c.BORDER_ACCENT};
                selection-background-color: {c.ACCENT_PRIMARY};
                selection-color: {c.BG_BASE};
            }}
            """
        )

    # --- Adapter Selection ---
    def _sync_gpu_selector(self, snapshot: GpuWorkerSnapshot):
        gpus = snapshot.gpus or []
        keys = [_gpu_key(g, i) for i, g in enumerate(gpus)]

        if keys != self._known_gpu_keys:
            self._known_gpu_keys = keys
            self._gpu_selector.blockSignals(True)
            self._gpu_selector.clear()

            for i, gpu in enumerate(gpus):
                key = keys[i]
                role = "iGPU" if gpu.is_igpu else ("dGPU" if gpu.is_igpu is False else f"GPU {i}")
                label = f"[{role}] {gpu.name or f'Adapter {i}'}"
                self._gpu_selector.addItem(label, userData=key)

            default_idx = next(
                (i for i, g in enumerate(gpus) if g.is_igpu is False),
                0,
            )
            if self._selected_gpu_key in keys:
                default_idx = keys.index(self._selected_gpu_key)

            if keys:
                self._gpu_selector.setCurrentIndex(default_idx)
                self._selected_gpu_key = keys[default_idx]
            else:
                self._selected_gpu_key = None

            self._gpu_selector.blockSignals(False)

            multi_gpu = len(keys) > 1
            self._gpu_selector.setVisible(multi_gpu)
            self._gpu_selector_label.setVisible(multi_gpu)

    def _on_gpu_selected(self, index: int):
        if index < 0:
            return
        self._selected_gpu_key = self._gpu_selector.itemData(index)
        self._rendered_static_key = None

        if self._selected_gpu_key:
            self._temp_graph.set_data(self._temp_history.get(self._selected_gpu_key, []))
            self._util_graph.set_data(self._util_history.get(self._selected_gpu_key, []))

        self.update_cards()

    def _get_active_gpu(self, snapshot: GpuWorkerSnapshot) -> GpuInfo | None:
        gpus = snapshot.gpus or []
        if not gpus:
            return None
        for i, gpu in enumerate(gpus):
            if _gpu_key(gpu, i) == self._selected_gpu_key:
                return gpu
        return gpus[0]

    # --- Static Specs Update (Only on GPU switch or Eco Mode state change) ---
    def _update_static_specs(self, gpu: GpuInfo, eco_mode: bool):
        key = _gpu_key(gpu, 0)
        is_dgpu_asleep = bool(eco_mode and gpu.is_igpu is False)

        if self._rendered_static_key == key and self._rendered_eco_state == is_dgpu_asleep:
            return

        self._rendered_static_key = key
        self._rendered_eco_state = is_dgpu_asleep

        self._static_card.update_row("Adapter", gpu.name or "Unknown GPU")
        self._static_card.update_row("Vendor", gpu.vendor or "Unknown")

        if gpu.is_igpu is True:
            gpu_type = "Integrated (iGPU)"
        elif gpu.is_igpu is False:
            gpu_type = "Discrete (dGPU)"
        else:
            gpu_type = "Hardware GPU"
        if gpu.is_igpu is True:
            gpu_type = "Integrated (iGPU)"
        elif gpu.is_igpu is False:
            gpu_type = "Discrete (dGPU)"
        else:
            gpu_type = "Hardware GPU"
        self._static_card.update_row("Type", gpu_type)

        if gpu.vram_total_mb is not None and gpu.vram_total_mb > 0:
            self._static_card.update_row("Dedicated VRAM", _format_mb(gpu.vram_total_mb))
        else:
            self._static_card.update_row("Dedicated VRAM", "Shared System Pool")

        if is_dgpu_asleep:
            self._static_card.update_row("Power State", "Eco Mode (Powered Off)", ThemeColors.STATUS_WARN)
        else:
            self._static_card.update_row("Power State", "Active", ThemeColors.STATUS_OK)
    # --- Graph & Card Polling ---
    def update_graphs(self):
        pending = self.worker.drain_pending_snapshots()
        if not pending:
            return

        self._latest_snapshot = pending[-1]
        self._sync_gpu_selector(self._latest_snapshot)

        for snapshot in pending:
            for i, gpu in enumerate(snapshot.gpus or []):
                key = _gpu_key(gpu, i)
                t_hist = self._temp_history.setdefault(key, [])
                u_hist = self._util_history.setdefault(key, [])

                t_hist.append(float(gpu.temperature_c) if gpu.temperature_c is not None else 0.0)
                u_hist.append(float(gpu.utilization_pct) if gpu.utilization_pct is not None else 0.0)

                if len(t_hist) > 240:
                    del t_hist[:-240]
                if len(u_hist) > 240:
                    del u_hist[:-240]

        if self._selected_gpu_key:
            self._temp_graph.set_data(self._temp_history.get(self._selected_gpu_key, []))
            self._util_graph.set_data(self._util_history.get(self._selected_gpu_key, []))

    def update_cards(self):
        if not self._latest_snapshot:
            return

        gpu = self._get_active_gpu(self._latest_snapshot)
        if gpu is None:
            for row in ("Adapter", "Vendor", "Type", "Dedicated VRAM", "Power State"):
                self._static_card.update_row(row, FIRMWARE_NA)
            for row in ("Temperature", "Utilization", "3D / Video", "Core / Mem", "Power Draw", "Fan Speed"):
                self._telemetry_card.update_row(row, FIRMWARE_NA)
            for row in ("Dedicated Used", "Dedicated Free", "Shared Mem"):
                self._memory_card.update_row(row, FIRMWARE_NA)
            return

        self._update_static_specs(gpu, self._latest_snapshot.eco_mode)

        if gpu.temperature_c is not None:
            t_color = ThemeColors.STATUS_ERR if gpu.temperature_c >= 85 else None
            self._telemetry_card.update_row("Temperature", f"{gpu.temperature_c:.1f} °C", t_color)
        else:
            self._telemetry_card.update_row("Temperature", FIRMWARE_NA)

        if gpu.utilization_pct is not None:
            u_color = ThemeColors.STATUS_WARN if gpu.utilization_pct >= 85 else None
            self._telemetry_card.update_row("Utilization", f"{gpu.utilization_pct}%", u_color)
        else:
            self._telemetry_card.update_row("Utilization", FIRMWARE_NA)

        if gpu.eng_3d_pct is not None or gpu.eng_video_decode_pct is not None:
            d3 = f"{gpu.eng_3d_pct:.0f}%" if gpu.eng_3d_pct is not None else "--"
            vd = f"{gpu.eng_video_decode_pct:.0f}%" if gpu.eng_video_decode_pct is not None else "--"
            self._telemetry_card.update_row("3D / Video", f"{d3} / {vd}")
        else:
            self._telemetry_card.update_row("3D / Video", FIRMWARE_NA)

        if gpu.core_clock_mhz is not None or gpu.mem_clock_mhz is not None:
            c_clk = f"{gpu.core_clock_mhz}" if gpu.core_clock_mhz is not None else "--"
            m_clk = f"{gpu.mem_clock_mhz}" if gpu.mem_clock_mhz is not None else "--"
            self._telemetry_card.update_row("Core / Mem", f"{c_clk} / {m_clk} MHz")
        else:
            self._telemetry_card.update_row("Core / Mem", FIRMWARE_NA)

        if gpu.power_w is not None:
            self._telemetry_card.update_row("Power Draw", f"{gpu.power_w:.1f} W")
        else:
            self._telemetry_card.update_row("Power Draw", FIRMWARE_NA)

        if gpu.fan_speed_pct is not None:
            self._telemetry_card.update_row("Fan Speed", f"{gpu.fan_speed_pct}%")
        else:
            self._telemetry_card.update_row("Fan Speed", FIRMWARE_NA)

        if gpu.vram_used_mb is not None and gpu.vram_total_mb and gpu.vram_total_mb > 0:
            pct = (gpu.vram_used_mb / gpu.vram_total_mb) * 100.0
            free_mb = max(0.0, gpu.vram_total_mb - gpu.vram_used_mb)
            self._memory_card.update_row(
                "Dedicated Used", f"{_format_mb(gpu.vram_used_mb)} ({pct:.1f}%)"
            )
            self._memory_card.update_row("Dedicated Free", _format_mb(free_mb))
        elif gpu.vram_used_mb is not None:
            self._memory_card.update_row("Dedicated Used", _format_mb(gpu.vram_used_mb))
            self._memory_card.update_row("Dedicated Free", FIRMWARE_NA)
        else:
            self._memory_card.update_row("Dedicated Used", FIRMWARE_NA)
            self._memory_card.update_row("Dedicated Free", FIRMWARE_NA)

        if gpu.shared_mem_used_mb is not None:
            self._memory_card.update_row("Shared Mem", _format_mb(gpu.shared_mem_used_mb))
        else:
            self._memory_card.update_row("Shared Mem", FIRMWARE_NA)

    # --- Lifecycle ---
    def showEvent(self, event):
        super().showEvent(event)
        # Reset scrollbars to top-left when entering page
        self._scroll_area.horizontalScrollBar().setValue(0)
        self._scroll_area.verticalScrollBar().setValue(0)
        if not self.thread.isRunning():
            self.worker._stop_event.clear()
            self.thread.start()
            self.graph_timer.start(250)
            self.card_timer.start(1000)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.window().isMinimized():
            return
        self.graph_timer.stop()
        self.card_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker.shutdown()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait()

    def closeEvent(self, event: QCloseEvent):
        self.graph_timer.stop()
        self.card_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker.shutdown()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.wait(2000)
        super().closeEvent(event)

    def refresh_theme(self):
        self._style_header()
        self._temp_graph.refresh_theme()
        self._util_graph.refresh_theme()
        self._static_card.refresh_theme()
        self._telemetry_card.refresh_theme()
        self._memory_card.refresh_theme()