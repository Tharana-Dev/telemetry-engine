import threading
import time
from collections import deque

from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import CpuWorkerSnapshot


class CpuWorker(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self._data_queue = deque(maxlen=240)  # 60s @ 4 Hz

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
        self._data.get_cpu_snapshot()
        self._data.get_thermal_snapshot()
        if self._stop_event.wait(0.25):
            self.finished.emit()
            return

        while not self._stop_event.is_set():
            cpu = self._data.get_cpu_snapshot()
            thermal = self._data.get_thermal_snapshot()

            cpu_usage = cpu.usage_pct if (cpu and cpu.usage_pct is not None) else None
            cpu_freq = cpu.current_freq_mhz if (cpu and cpu.current_freq_mhz is not None) else None

            cpu_name = thermal.cpu_name if (thermal and thermal.cpu_name) else None
            cpu_temp = thermal.cpu_temp if (thermal and thermal.cpu_temp is not None) else None
            cpu_temp_max = thermal.cpu_temp_max if (thermal and thermal.cpu_temp_max is not None) else None
            cpu_vendor = thermal.cpu_vendor if (thermal and thermal.cpu_vendor) else None
            base_speed = (
                cpu.base_freq_mhz
                if cpu and cpu.base_freq_mhz is not None
                else (thermal.cpu_base_speed_mhz if thermal else None)
            )

            worker_snap = CpuWorkerSnapshot(
                cpu_name=cpu_name,
                cpu_usage_pct=cpu_usage,
                cpu_freq_mhz=cpu_freq,
                cpu_temp=cpu_temp,
                cpu_temp_max=cpu_temp_max,
                cpu_vendor=cpu_vendor,
                cpu_base_speed_mhz=base_speed,
            )

            self._data_queue.append(worker_snap)
            self._stop_event.wait(0.25)

        self.finished.emit()


    def drain_pending_snapshots(self) -> list[CpuWorkerSnapshot]:
        pending = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending
