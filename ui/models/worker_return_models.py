from dataclasses import dataclass

from engine.models import GpuInfo


@dataclass(frozen=True)
class CpuWorkerSnapshot:
    cpu_name: str | None = None
    cpu_usage_pct: float | None = None
    cpu_freq_mhz: int | None = None
    cpu_temp: float | None = None
    cpu_temp_max: float | None = None
    cpu_vendor: str | None = "Unknown"
    cpu_base_speed_mhz: int | None = None

@dataclass(frozen=True)
class DashboardSnapshot:
    cpu_name: str | None = None
    cpu_usage_pct: float | None = None
    cpu_freq_mhz: int | None = None
    cpu_temp: float | None = None
    board_vendor: str | None = None

    ram_total_gb: float | None = None
    ram_used_gb: float | None = None
    ram_used_pct: float | None = None

    igpu_name: str | None = None
    igpu_temp: float | None = None
    igpu_usage_pct: int | None = None
    dgpu_name: str | None = None
    gpu_temp: float | None = None
    gpu_usage_pct: int | None = None
    gpu_power_w: float | None = None


    battery_capacity: int | None = None
    battery_status: str | None = None
    battery_online: bool | None = None
    battery_health: float | None = None
    battery_watts: float | None = None

    disk_read_bps: float | None = None
    disk_write_bps: float | None = None
    disk_space_used_pct: float | None = None
    disk_space_free_gb: float | None = None

    net_status: str | None = None
    net_download_bps: float | None = None
    net_upload_bps: float | None = None
    net_latency_ms: float | None = None



@dataclass(frozen=True)
class DiskWorkerSnapshot:
    device: str | None
    read_bps: float | None
    write_bps: float | None
    total_bytes: int | None
    used_bytes: int | None
    free_bytes: int | None
    percent: float | None  

@dataclass(frozen=True)
class GpuWorkerSnapshot:
    gpus: list[GpuInfo]
    is_available: bool
    igpu_name: str | None
    eco_mode: bool = False


@dataclass(frozen=True)
class MemoryWorkerSnapshot:
    total_gb: float | None
    used_gb: float | None
    used_pct: float | None
    available_gb: float | None

@dataclass(frozen=True)
class NetworkWorkerSnapshot:
    interface: str | None = None
    status: str | None = None
    download_bps: float | None = None
    upload_bps: float | None = None
    rx_bytes: int | None = None
    tx_bytes: int | None = None
    rx_packets: int | None = None
    tx_packets: int | None = None
    total_bytes: int | None = None
    latency_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float | None = None
    rx_errors: int | None = None
    tx_errors: int | None = None
    rx_drops: int | None = None
    tx_drops: int | None = None
    device_ip: str | None = None
    device_mac: str | None = None
    router_ip: str | None = None
    router_mac: str | None = None
    ssid: str | None = None
    signal_strength: int | None = None
    location_denied: bool = False

@dataclass(frozen=True, slots=True)
class BatteryWorkerSnapshot:
    present: bool = False
    online: bool | None = None
    status: str | None = None
    capacity: float | None = None
    power_watts: float | None = None
    hours_left: float | None = None
    health_percent: float | None = None
    remaining_mwh: int | None = None
    designed_mwh: int | None = None
    full_charged_mwh: int | None = None
    cycle_count: int | str | None = None
    chemistry: str | None = None
