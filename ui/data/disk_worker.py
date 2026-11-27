import threading
import time
from collections import deque
from ui.models.worker_return_models import DiskWorkerSnapshot
from PySide6.QtCore import QObject, Signal
from ui.models.get_sampler import get_sampler
from engine.logger import logger


class DiskWorker(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()

        self._stop_event = threading.Event()
        # 240 ticks at 0.25s (4 Hz) = 60 seconds of history
        self._data_queue = deque(maxlen=240)

        try:
            self._data = get_sampler()
        except Exception as e:
            logger.error(f"Failed to initialize collector: {e}")
            self._data = None

    def work(self):
        if self._data is None:
            self.finished.emit()
            return

        # Prime the baselines
        time.sleep(1.0)
        self._data.get_disk_io_snapshot()
        self._data.get_disk_space_snapshot()
        time.sleep(0.25)

        tick = 0
        cached_space: dict[str, object] = {}

        while not self._stop_event.is_set():
            disk_io_list = self._data.get_disk_io_snapshot()

            if disk_io_list:
                # Refresh disk space once every 4 ticks (1 second)
                if tick % 4 == 0:
                    for d in disk_io_list:
                        cached_space[d.device] = self._data.get_disk_space_snapshot(d.device)

                per_drive_snaps: dict[str, DiskWorkerSnapshot] = {}
                for d in disk_io_list:
                    space = cached_space.get(d.device)
                    per_drive_snaps[d.device] = DiskWorkerSnapshot(
                        device=d.device,
                        read_bps=d.read_bps,
                        write_bps=d.write_bps,
                        total_bytes=space.total_bytes if space else None,
                        used_bytes=space.used_bytes if space else None,
                        free_bytes=space.free_bytes if space else None,
                        percent=space.percent if space else None,
                    )

                self._data_queue.append(per_drive_snaps)

            tick += 1
            time.sleep(0.25)

        self.finished.emit()

    def drain_pending_snapshots(self) -> list[dict[str, DiskWorkerSnapshot]]:
        pending = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending
