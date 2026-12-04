from abc import ABC, abstractmethod

from engine.models import (
    BatterySnapshot,
    CpuSnapshot,
    DiskIOSnapshot,
    DiskSpaceSnapshot,
    MemorySnapshot,
    NetworkSnapshot,
    ThermalSnapshot,
)


class BaseSystemCollector(ABC):
    @abstractmethod
    def get_cpu_snapshot(self) -> CpuSnapshot | None:
        ...

    @abstractmethod
    def get_memory_snapshot(self) -> MemorySnapshot | None:
        ...

    @abstractmethod
    def get_battery_snapshot(self) -> BatterySnapshot | None:
        ...

    @abstractmethod
    def get_thermal_snapshot(self) -> ThermalSnapshot | None:
        ...

    @abstractmethod
    def get_disk_io_snapshot(self) -> list[DiskIOSnapshot] | None:
        ...

    @abstractmethod
    def get_disk_space_snapshot(self, path: str | None = None) -> DiskSpaceSnapshot | None:
        ...

    @abstractmethod
    def get_network_snapshot(self) -> list[NetworkSnapshot] | None:
        ...

    @abstractmethod
    def get_system_health(self) -> dict[str, str | None]:
        ...

    def close(self) -> None:
        """Optional cleanup hook for background threads or native handles."""

    def get_all_disk_space_snapshots(self) -> list[DiskSpaceSnapshot]:
        """Return space snapshots for all drives (defaults to root drive)."""
        snap = self.get_disk_space_snapshot()
        return [snap] if snap is not None else []

