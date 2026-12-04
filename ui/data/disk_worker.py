import threading
import time
from collections import deque

from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import DiskWorkerSnapshot


def _norm_drive(dev: str | None) -> str:
    return dev.rstrip("\\/").upper() if dev else ""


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
        self._data.get_all_disk_space_snapshots()
        time.sleep(0.25)

        tick = 0
        cached_space: dict[str, object] = {}

        while not self._stop_event.is_set():
            disk_io_list = self._data.get_disk_io_snapshot() or []

            # Refresh all logical drives' space once every 4 ticks (1 second)
            if tick % 4 == 0:
                all_spaces = self._data.get_all_disk_space_snapshots()
                cached_space = {
                    _norm_drive(s.device): s for s in all_spaces if s.device
                }

            io_by_drive = {
                _norm_drive(d.device): d for d in disk_io_list if d.device
            }
            all_drives = list(dict.fromkeys([*cached_space.keys(), *io_by_drive.keys()]))

            if all_drives:
                per_drive_snaps: dict[str, DiskWorkerSnapshot] = {}
                for drive in all_drives:
                    io_snap = io_by_drive.get(drive)
                    space = cached_space.get(drive)
                    per_drive_snaps[drive] = DiskWorkerSnapshot(
                        device=drive,
                        read_bps=io_snap.read_bps if io_snap else 0.0,
                        write_bps=io_snap.write_bps if io_snap else 0.0,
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
