import os
import psutil

from syspulse.disk_io import DiskMonitor
from engine.models import DiskIOSnapshot, DiskSpaceSnapshot


class UniversalDiskSampler:
    def __init__(self) -> None:
        self.root_path = os.path.abspath(os.sep)
        self._io_sampler = DiskMonitor()
        # Prime PDH baseline on startup
        self._io_sampler.get_io_snapshot()

    def get_space_snapshot(self) -> DiskSpaceSnapshot:
        try:
            usage = psutil.disk_usage(self.root_path)
            return DiskSpaceSnapshot(
                total_bytes=usage.total,
                used_bytes=usage.used,
                free_bytes=usage.free,
                percent=round((usage.used / usage.total) * 100, 1) if usage.total > 0 else 0.0,
            )
        except (FileNotFoundError, PermissionError):
            return DiskSpaceSnapshot(
                total_bytes=None,
                used_bytes=None,
                free_bytes=None,
                percent=None,
            )

    def get_io_snapshot(self) -> None | list[DiskIOSnapshot]:
        try:
            data = self._io_sampler.get_io_snapshot()
        except (OSError, RuntimeError):
            return None

        if data is None or not data.read_bps or not data.write_bps:
            return []

        return [
            DiskIOSnapshot(
                device=data.primary_disk,
                read_bps=data.read_bps[0],
                write_bps=data.write_bps[0],
            )
        ]

    def close(self) -> None:
        self._io_sampler.close()

    def __del__(self) -> None:
        self.close()
