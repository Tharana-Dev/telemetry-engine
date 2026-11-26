from PySide6.QtCore import QThread, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.data.battery_worker import BatteryWorker
from ui.widgets.live_graph import LiveGraph
from ui.widgets.stat_card import StatCard


def _format_hours_left(
    hours: float | None,
    online: bool | None = None,
    status: str | None = None,
    remaining_mwh: int | None = None,
    power_watts: float | None = None,
) -> str:
    if online or status in ("Plugged In", "Charging", "Full"):
        return "N/A (AC Power)"

    # Fallback: estimate from remaining mWh and live discharge wattage
    if hours is None and remaining_mwh and power_watts and power_watts > 0.1:
        hours = remaining_mwh / (power_watts * 1000.0)

    if hours is None:
        return "Calculating..."

    total_mins = int(round(hours * 60))
    hrs, mins = divmod(total_mins, 60)
    return f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"


class BatteryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(32, 32, 32, 32)
        self._layout.setSpacing(20)

        # 1. Setup Graphs (Charge % and Live Power Draw / Charge Rate in Watts)
        self._graph_layout = QHBoxLayout()
        self._graph_layout.setSpacing(20)

        self._charge_graph = LiveGraph("Battery Charge", "Charge (%)", (0, 100))
        self._power_graph = LiveGraph("Power Rate", "Power (W)", (0, 65))
        self._graph_layout.addWidget(self._charge_graph)
        self._graph_layout.addWidget(self._power_graph)

        # 2. Setup Stat Cards (Live Status & Hardware Health)
        self._stats_layout = QHBoxLayout()
        self._stats_layout.setSpacing(20)

        self._status_card = StatCard(
            "Live Status",
            ["Status", "Power Source", "Power Rate", "Time Remaining"],
        )
        self._health_card = StatCard(
            "Battery Health & Specs",
            ["Health", "Capacity (Current / Full)", "Design Capacity", "Cycle Count", "Chemistry"],
        )

        self._stats_layout.addWidget(self._status_card)
        self._stats_layout.addWidget(self._health_card)

        self._layout.addLayout(self._graph_layout, stretch=3)
        self._layout.addLayout(self._stats_layout, stretch=1)

        # 3. Data & Threading
        self._charge_data: list[float] = []
        self._power_data: list[float] = []

        self.thread = QThread()
        self.worker = BatteryWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.work)
        self.worker.finished.connect(self.thread.quit)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_graphs)

    def update_graphs(self):
        pending = self.worker.drain_pending_snapshots()
        if not pending:
            return

        valid_samples = [s for s in pending if s.present]
        if not valid_samples:
            self._charge_data.append(0.0)
            self._power_data.append(0.0)
        else:
            charges = [s.capacity for s in valid_samples if s.capacity is not None]
            watts = [s.power_watts for s in valid_samples if s.power_watts is not None]

            avg_charge = sum(charges) / len(charges) if charges else 0.0
            avg_watts = sum(watts) / len(watts) if watts else 0.0

            self._charge_data.append(round(avg_charge, 2))
            self._power_data.append(round(avg_watts, 2))

        self._charge_data = self._charge_data[-600:]
        self._power_data = self._power_data[-600:]

        latest = pending[-1]


        if not latest.present:
            self._status_card.update_row("Status", "No Battery Detected")
            self._status_card.update_row("Power Source", "AC Power")
            self._status_card.update_row("Power Rate", "N/A")
            self._status_card.update_row(
                "Time Remaining",
                _format_hours_left(
                    latest.hours_left,
                    latest.online,
                    latest.status,
                    latest.remaining_mwh,
                    latest.power_watts,
                ),
            )
            self._health_card.update_row("Health", "N/A")
            self._health_card.update_row("Capacity (Current / Full)", "N/A")
            self._health_card.update_row("Design Capacity", "N/A")
            self._health_card.update_row("Cycle Count", "N/A")
            self._health_card.update_row("Chemistry", "N/A")
        else:
            # Status card
            if latest.status:
                self._status_card.update_row("Status", latest.status)

            if latest.online is not None:
                self._status_card.update_row(
                    "Power Source", "AC Adapter" if latest.online else "Battery"
                )

            if latest.power_watts is not None:
                if latest.online and latest.power_watts == 0.0:
                    watts_str = "0.00 W (Wall Power)"
                else:
                    watts_str = f"{latest.power_watts:.2f} W"
            else:
                watts_str = "N/A"

            self._status_card.update_row("Power Rate", watts_str)
            self._status_card.update_row(
                "Time Remaining",
                _format_hours_left(
                    latest.hours_left,
                    latest.online,
                    latest.status,
                    latest.remaining_mwh,
                    latest.power_watts,
                ),
            )

            # Health & Specs card
            if latest.health_percent is not None:
                health_color = (
                    "#ff4444"
                    if latest.health_percent < 60.0
                    else ("#ffaa00" if latest.health_percent < 80.0 else None)
                )
                self._health_card.update_row(
                    "Health", f"{latest.health_percent:.1f} %", health_color
                )
            else:
                self._health_card.update_row("Health", "N/A")

            if (
                latest.remaining_mwh is not None
                and latest.full_charged_mwh is not None
            ):
                self._health_card.update_row(
                    "Capacity (Current / Full)",
                    f"{latest.remaining_mwh:,} / {latest.full_charged_mwh:,} mWh",
                )
            elif latest.remaining_mwh is not None:
                self._health_card.update_row(
                    "Capacity (Current / Full)", f"{latest.remaining_mwh:,} mWh"
                )

            if latest.designed_mwh is not None:
                self._health_card.update_row(
                    "Design Capacity", f"{latest.designed_mwh:,} mWh"
                )

            if latest.cycle_count is not None:
                self._health_card.update_row("Cycle Count", str(latest.cycle_count))

            if latest.chemistry:
                self._health_card.update_row("Chemistry", latest.chemistry)

        self._charge_graph.set_data(self._charge_data)
        self._power_graph.set_data(self._power_data)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.thread.isRunning():
            self.worker._stop_event.clear()
            self.thread.start()
            self.timer.start(1000)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.window().isMinimized():
            return
        self.timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait()

    def closeEvent(self, event: QCloseEvent):
        self.timer.stop()
        if hasattr(self, "worker") and self.worker:
            self.worker._stop_event.set()
        if hasattr(self, "thread") and self.thread.isRunning():
            self.thread.wait(2000)
        super().closeEvent(event)

    def refresh_theme(self):
        self._charge_graph.refresh_theme()
        self._power_graph.refresh_theme()
        self._status_card.refresh_theme()
        self._health_card.refresh_theme()
