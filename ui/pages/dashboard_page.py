from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ui.data.dashboard_worker import DashboardDataCollector, DashboardSnapshot
from ui.system_probe import SystemProfile
from ui.widgets.dashboard_card import DashboardCard
from ui.widgets.system_banner import SystemBanner


class DashboardPage(QWidget):
    page_requested = Signal(str)

    def __init__(self, profile: SystemProfile, parent=None):
        super().__init__(parent)

        self.cards: dict[str, DashboardCard] = {}
        self._gpu_view_mode: str = "igpu"  # "igpu" or "dgpu"
        self._last_snapshot: DashboardSnapshot | None = None

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 28, 32, 28)
        main_layout.setSpacing(20)

        # 1. Grid expands evenly down to SystemBanner
        self.grid = QGridLayout()
        self.grid.setSpacing(20)
        self._grid()
        main_layout.addLayout(self.grid, stretch=1)

        # 2. System Banner at the BOTTOM
        self.system_banner = SystemBanner(profile, self)
        main_layout.addWidget(self.system_banner)

        # --- Threading ---
        self.thread = QThread()
        self.worker = DashboardDataCollector()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.work)
        self.worker.finished.connect(self.thread.quit)

        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.poll_worker_data)

    def _grid(self):
        columns = 3
        card_configs = [
            ("CPU", ["Speed", "Temp", "Board"]),
            ("Memory", ["Total", "Available", "Usage"]),
            ("GPU", ["iGPU", "dGPU", "Temp"]),
            ("Battery", ["Status", "Health", "Power"]),
            ("Disk", ["Read", "Write", "Used"]),
            ("Network", ["Download", "Upload", "Latency"]),
        ]

        for index, (title, rows) in enumerate(card_configs):
            row = index // columns
            col = index % columns

            card = DashboardCard(title=title, rows=rows, page_id=title.lower())
            card.clicked.connect(self.page_requested.emit)
            if title == "GPU":
                card.toggle_clicked.connect(self._toggle_gpu_view)

            self.cards[title] = card
            self.grid.addWidget(card, row, col)

        for i in range(columns):
            self.grid.setColumnStretch(i, 1)
        for r in range(2):
            self.grid.setRowStretch(r, 1)

    def _toggle_gpu_view(self) -> None:
        self._gpu_view_mode = "dgpu" if self._gpu_view_mode == "igpu" else "igpu"
        if "GPU" in self.cards:
            self.cards["GPU"].clear_sparkline()
        if self._last_snapshot is not None:
            self.update_ui(self._last_snapshot)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.thread.isRunning():
            self.worker._stop_event.clear()
            self.thread.start()
            self.ui_timer.start(1000)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.window().isMinimized():
            return
        self.ui_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait()

    def closeEvent(self, event: QCloseEvent):
        self.ui_timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.wait(2000)
        super().closeEvent(event)

    def poll_worker_data(self):
        pending = self.worker.drain_pending_snapshots()
        if not pending:
            return
        self.update_ui(pending[-1])

    def update_ui(self, snapshot: DashboardSnapshot):
        self._last_snapshot = snapshot

        # --- CPU CARD ---
        if "CPU" in self.cards:
            card = self.cards["CPU"]
            if snapshot.cpu_usage_pct is not None:
                color = (
                    "#ff4444"
                    if snapshot.cpu_usage_pct > 80
                    else ("#ffbb33" if snapshot.cpu_usage_pct > 50 else None)
                )
                badge = (
                    "HIGH"
                    if snapshot.cpu_usage_pct > 80
                    else ("MODERATE" if snapshot.cpu_usage_pct > 50 else "NOMINAL")
                )
                card.set_hero(f"{snapshot.cpu_usage_pct:.1f}%", snapshot.cpu_usage_pct, color)
                card.set_badge(badge, color)
                card.push_sparkline(snapshot.cpu_usage_pct, color)

            if snapshot.cpu_freq_mhz is not None:
                card.update_row("Speed", f"{snapshot.cpu_freq_mhz / 1000:.2f} GHz")

            if snapshot.cpu_temp is not None:
                t_color = "#ff4444" if snapshot.cpu_temp > 85 else None
                card.update_row("Temp", f"{snapshot.cpu_temp:.1f} °C", t_color)
            else:
                card.update_row("Temp", "Admin Required", "#ffbb33")

            card.update_row(
                "Board",
                snapshot.board_vendor if snapshot.board_vendor else "Admin Required",
                "#ffbb33" if not snapshot.board_vendor else None,
            )

        # --- MEMORY CARD ---
        if "Memory" in self.cards:
            card = self.cards["Memory"]
            if snapshot.ram_used_gb is not None:
                card.set_hero(f"{snapshot.ram_used_gb:.1f} GB", snapshot.ram_used_pct)
            if snapshot.ram_total_gb is not None:
                card.update_row("Total", f"{snapshot.ram_total_gb:.1f} GB")
            if snapshot.ram_total_gb is not None and snapshot.ram_used_gb is not None:
                avail = max(0.0, snapshot.ram_total_gb - snapshot.ram_used_gb)
                card.update_row("Available", f"{avail:.1f} GB")
            if snapshot.ram_used_pct is not None:
                mem_color = "#ff4444" if snapshot.ram_used_pct > 85 else None
                card.set_badge(f"{snapshot.ram_used_pct:.0f}% USED", mem_color)
                card.update_row("Usage", f"{snapshot.ram_used_pct:.1f}%", mem_color)
                card.push_sparkline(snapshot.ram_used_pct, mem_color)

        # --- GPU CARD (Flips cleanly between iGPU overview and dGPU telemetry) ---
        if "GPU" in self.cards:
            card = self.cards["GPU"]
            has_dgpu = bool(snapshot.dgpu_name)
            if not has_dgpu:
                self._gpu_view_mode = "igpu"

            card.set_toggle(
                visible=has_dgpu,
                text="dGPU ⇄ iGPU" if self._gpu_view_mode == "dgpu" else "iGPU ⇄ dGPU",
            )

            if self._gpu_view_mode == "dgpu" and has_dgpu:
                load_val = snapshot.gpu_usage_pct
                hero_txt = f"{load_val}%" if load_val is not None else "Active"
                card.set_hero(hero_txt, float(load_val) if load_val is not None else None, "#00ff00")
                card.set_badge("DISCRETE", "#00ff00")
                card.push_sparkline(
                    float(load_val) if load_val is not None else (snapshot.gpu_temp or 0.0),
                    "#00ff00",
                )

                card.update_row("iGPU", snapshot.dgpu_name, "#00ff00", label_override="Model")
                power_txt = f"{snapshot.gpu_power_w:.1f} W" if snapshot.gpu_power_w is not None else "--"
                card.update_row("dGPU", power_txt, label_override="Power")
                if snapshot.gpu_temp is not None:
                    g_color = "#ff4444" if snapshot.gpu_temp > 85 else None
                    card.update_row("Temp", f"{snapshot.gpu_temp:.1f} °C", g_color, label_override="Temp")
                else:
                    card.update_row("Temp", "--", label_override="Temp")
            else:
                gpu_label = "Hybrid" if has_dgpu else "Integrated"
                card.set_hero(gpu_label, None, "#00ff00" if has_dgpu else None)
                card.set_badge("HYBRID" if has_dgpu else "ONBOARD", "#00ff00" if has_dgpu else None)
                if snapshot.gpu_temp is not None:
                    card.push_sparkline(snapshot.gpu_temp)

                card.update_row(
                    "iGPU",
                    snapshot.igpu_name if snapshot.igpu_name else "Admin Required",
                    "#ffbb33" if not snapshot.igpu_name else None,
                    label_override="iGPU",
                )
                card.update_row(
                    "dGPU",
                    snapshot.dgpu_name if has_dgpu else "Standby / None",
                    "#00ff00" if has_dgpu else None,
                    label_override="dGPU",
                )
                if snapshot.gpu_temp is not None:
                    g_color = "#ff4444" if snapshot.gpu_temp > 85 else None
                    card.update_row("Temp", f"{snapshot.gpu_temp:.1f} °C", g_color, label_override="Temp")
                else:
                    card.update_row("Temp", "--", label_override="Temp")
        # --- BATTERY CARD ---
        if "Battery" in self.cards:
            card = self.cards["Battery"]
            if snapshot.battery_capacity is not None:
                color = "#ff4444" if snapshot.battery_capacity < 20 else None
                card.set_hero(f"{snapshot.battery_capacity}%", snapshot.battery_capacity, color)
                card.push_sparkline(float(snapshot.battery_capacity), color)

            if snapshot.battery_online is not None:
                card.set_badge(
                    "AC POWER" if snapshot.battery_online else "ON BATTERY",
                    "#00ff00" if snapshot.battery_online else "#ffbb33",
                )

            card.update_row(
                "Status",
                snapshot.battery_status if snapshot.battery_status else "No Battery",
            )

            if snapshot.battery_health is not None:
                health_color = "#ff4444" if snapshot.battery_health < 80 else None
                card.update_row("Health", f"{snapshot.battery_health:.0f}%", health_color)
            else:
                card.update_row("Health", "--")

            if snapshot.battery_watts is not None:
                watts_txt = (
                    "0.00 W (Wall)"
                    if snapshot.battery_online and snapshot.battery_watts == 0.0
                    else f"{snapshot.battery_watts:.2f} W"
                )
                card.update_row("Power", watts_txt)
            else:
                card.update_row("Power", "--")

        # --- DISK CARD ---
        if "Disk" in self.cards:
            card = self.cards["Disk"]
            if snapshot.disk_space_free_gb is not None:
                card.set_hero(
                    f"{snapshot.disk_space_free_gb:.1f} GB Free",
                    snapshot.disk_space_used_pct,
                )
            if snapshot.disk_space_used_pct is not None:
                d_color = "#ff4444" if snapshot.disk_space_used_pct > 90 else None
                card.set_badge(f"{snapshot.disk_space_used_pct:.0f}% FULL", d_color)
                card.update_row("Used", f"{snapshot.disk_space_used_pct:.1f}%", d_color)

            total_mb_s = (
                (snapshot.disk_read_bps or 0.0) + (snapshot.disk_write_bps or 0.0)
            ) / (1024**2)
            card.push_sparkline(total_mb_s)

            if snapshot.disk_read_bps is not None:
                card.update_row("Read", self._format_speed(snapshot.disk_read_bps))
            if snapshot.disk_write_bps is not None:
                card.update_row("Write", self._format_speed(snapshot.disk_write_bps))

        # --- NETWORK CARD ---
        if "Network" in self.cards:
            card = self.cards["Network"]
            if snapshot.net_download_bps and snapshot.net_download_bps > 0:
                down_mbps = snapshot.net_download_bps / 1_000_000
                card.set_hero(f"{down_mbps:.1f} Mbps")
            else:
                card.set_hero("Idle")

            total_mbps = (
                (snapshot.net_download_bps or 0.0) + (snapshot.net_upload_bps or 0.0)
            ) / 1_000_000
            card.push_sparkline(total_mbps)

            if snapshot.net_status:
                n_color = "#00ff00" if snapshot.net_status == "CONNECTED" else "#ff4444"
                card.set_badge(snapshot.net_status, n_color)

            if snapshot.net_download_bps is not None:
                card.update_row("Download", self._format_speed(snapshot.net_download_bps))
            if snapshot.net_upload_bps is not None:
                card.update_row("Upload", self._format_speed(snapshot.net_upload_bps))

            if snapshot.net_latency_ms is not None:
                lat_color = (
                    "#00ff00"
                    if snapshot.net_latency_ms < 60
                    else ("#ffaa00" if snapshot.net_latency_ms < 150 else "#ff4444")
                )
                card.update_row("Latency", f"{snapshot.net_latency_ms:.1f} ms", lat_color)
            else:
                card.update_row("Latency", "--")

    def _format_speed(self, bytes_per_sec: float | None) -> str:
        if bytes_per_sec is None or bytes_per_sec == 0:
            return "0 B/s"
        if bytes_per_sec < 1024:
            return f"{bytes_per_sec:.0f} B/s"
        elif bytes_per_sec < 1024**2:
            return f"{bytes_per_sec / 1024:.1f} KB/s"
        elif bytes_per_sec < 1024**3:
            return f"{bytes_per_sec / (1024**2):.1f} MB/s"
        else:
            return f"{bytes_per_sec / (1024**3):.2f} GB/s"

    def refresh_theme(self):
        for card in self.cards.values():
            card.refresh_theme()
        self.system_banner.refresh_theme()
