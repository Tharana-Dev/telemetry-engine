from engine.models import MemorySnapshot
from syspulse import memory

_BYTES_TO_GB = 1024 ** 3


class UniversalMemorySampler:
    def get_snapshot(self) -> MemorySnapshot:
        try:
            mem = memory.virtual_memory()
            return MemorySnapshot(
                total_gb=round(mem.total / _BYTES_TO_GB, 2),
                used_gb=round(mem.used / _BYTES_TO_GB, 2),
                available_gb=round(mem.available / _BYTES_TO_GB, 2),
                used_pct=round(mem.percent, 2),
            )
        except OSError:
            return MemorySnapshot(
                total_gb=None,
                used_gb=None,
                available_gb=None,
                used_pct=None,
            )
