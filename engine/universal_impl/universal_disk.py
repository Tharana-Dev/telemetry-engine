import os

from syspulse.disk import all_disks, disk_usage
from syspulse.disk_io import DiskMonitor
from engine.models import DiskIOSnapshot, DiskSpaceSnapshot


class UniversalDiskSampler:
    def __init__(self) -> None:
        self.root_path = os.path.abspath(os.sep)
        self._io_sampler = DiskMonitor()
        # Prime PDH baseline on startup
        self._io_sampler.get_io_snapshot()

    def get_space_snapshot(self, path: str | None = None) -> DiskSpaceSnapshot:
        target = path or self.root_path
        if len(target) == 2 and target[1] == ":":
            target = f"{target}\\"

        try:
            usage = disk_usage(target)
            return DiskSpaceSnapshot(
                device=usage["path"],
                total_bytes=usage["total"],
                used_bytes=usage["used"],
                free_bytes=usage["free"],
                percent=round(usage["percent"], 1),
            )
        except OSError:
            return DiskSpaceSnapshot(
                device=target,
                total_bytes=None,
                used_bytes=None,
                free_bytes=None,
                percent=None,
            )

    def get_all_space_snapshots(self) -> list[DiskSpaceSnapshot]:
        return [
            DiskSpaceSnapshot(
                device=usage["path"],
                total_bytes=usage["total"],
                used_bytes=usage["used"],
                free_bytes=usage["free"],
                percent=round(usage["percent"], 1),
            )
            for usage in all_disks()
        ]

    def get_io_snapshot(self) -> None | list[DiskIOSnapshot]:
        try:
            data = self._io_sampler.get_io_snapshot()
        except (OSError, RuntimeError):
            return None

        if data is None or not data.read_bps or not data.write_bps:
            return []

        drives = [data.primary_disk, *(data.other_disks or [])]
        return [
            DiskIOSnapshot(
                device=drive,
                read_bps=r_bps,
                write_bps=w_bps,
            )
            for drive, r_bps, w_bps in zip(drives, data.read_bps, data.write_bps)
        ]

    def close(self) -> None:
        self._io_sampler.close()

    def __del__(self) -> None:
        self.close()
