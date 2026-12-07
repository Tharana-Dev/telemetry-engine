import threading
from collections import deque

from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import GpuWorkerSnapshot


class GpuWorker(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self._data_queue = deque(maxlen=240)  # 60s at 4 Hz (0.25s)

        try:
            self._data = get_sampler()
        except Exception as e:
            logger.error(f"Failed to initialize collector: {e}")
            self._data = None

    def work(self):
        if self._data is None:
            self.finished.emit()
            return

        # Prime initial delta sample
        self._data.get_thermal_snapshot()
        if self._stop_event.wait(0.25):
            self._cleanup()
            return

        while not self._stop_event.is_set():
            thermal = self._data.get_thermal_snapshot()

            worker_snap = GpuWorkerSnapshot(
                gpus=thermal.gpus if thermal else [],
                is_available=thermal.gpu_available if thermal else False,
                igpu_name=thermal.igpu_name if thermal else None,
                eco_mode=thermal.eco_mode if thermal else False,
            )

            self._data_queue.append(worker_snap)
            self._stop_event.wait(0.25)

        self._cleanup()


    def shutdown(self) -> None:
        self._stop_event.set()

    def _cleanup(self) -> None:
        if self._data is not None and hasattr(self._data, "close"):
            try:
                self._data.close()
            except Exception as e:
                logger.error(f"Failed to close collector in GpuWorker: {e}")
        self.finished.emit()

    def drain_pending_snapshots(self) -> list[GpuWorkerSnapshot]:
        pending = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending
