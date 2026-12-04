import threading
from collections import deque

from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import BatteryWorkerSnapshot


class BatteryWorker(QObject):
    finished = Signal()

    def __init__(self) -> None:
        super().__init__()

        self._stop_event = threading.Event()
        self._data_queue: deque[BatteryWorkerSnapshot] = deque(maxlen=600)

        try:
            self._data = get_sampler()
        except Exception as e:
            logger.error(f"Failed to initialize battery collector: {e}")
            self._data = None

    def work(self) -> None:
        if self._data is None:
            self.finished.emit()
            return

        # Initial warm-up read
        self._data.get_battery_snapshot()

        # Poll 4 times per second (250ms)
        while not self._stop_event.wait(0.25):
            battery = self._data.get_battery_snapshot()

            battery = self._data.get_battery_snapshot()

            if battery is None:
                worker_snap = BatteryWorkerSnapshot(present=False)
            else:
                worker_snap = BatteryWorkerSnapshot(
                    present=True,
                    online=battery.online,
                    status=battery.status,
                    capacity=battery.capacity,
                    power_watts=battery.power_watts,
                    hours_left=battery.hours_left,
                    health_percent=battery.health_percent,
                    remaining_mwh=battery.remaining_mwh,
                    designed_mwh=battery.designed_mwh,
                    full_charged_mwh=battery.full_charged_mwh,
                    cycle_count=battery.cycle_count,
                    chemistry=battery.chemistry,
                )

            self._data_queue.append(worker_snap)

        self.finished.emit()

    def stop(self) -> None:
        self._stop_event.set()

    def drain_pending_snapshots(self) -> list[BatteryWorkerSnapshot]:
        pending: list[BatteryWorkerSnapshot] = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending
