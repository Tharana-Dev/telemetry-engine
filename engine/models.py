from dataclasses import dataclass, field


@dataclass(frozen=True)
class MemorySnapshot:
    total_gb: float | None
    used_gb: float | None
    used_pct: float | None
    available_gb: float | None

@dataclass(frozen=True)
class CpuSnapshot:
    usage_pct: float | None
    current_freq_mhz: int | None = None  # <--- Live speed
    base_freq_mhz: int | None = None     # <--- Base speed

@dataclass(frozen=True, slots=True)
class BatterySnapshot:
    """Immutable engine model representing battery charge, power, and health."""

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


@dataclass(frozen=True)
class GpuInfo:
    index: int | None
    name: str | None
    temperature_c: float | None
    utilization_pct: int | None
    power_w: float | None
    fan_speed_pct: int | None

    # --- Extended telemetry (optional, defaults to None for Linux parity) ---
    vendor: str | None = None
    is_igpu: bool | None = None
    eng_3d_pct: float | None = None
    eng_video_decode_pct: float | None = None
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    shared_mem_used_mb: float | None = None
    core_clock_mhz: int | None = None
    mem_clock_mhz: int | None = None
    error: str | None = None


@dataclass(frozen=True)
class ThermalSnapshot:
    cpu_temp: float | None = None
    cpu_temp_max: float | None = None
    gpu_temp: float | None = None
    gpu_fan: int | None = None
    system_fans: dict[str, int] | None = None
    gpu_available: bool = True
    sensor_available: bool = True
    cpu_vendor: str | None = "Unknown"
    cpu_name: str | None = None
    cpu_base_speed_mhz: int | None = None
    board_vendor: str | None = "Unknown"
    igpu_name: str | None = None
    gpu_error: str | None = None
    sensor_error: str | None = None
    gpu_usage: int | None = None
    gpu_power_watts: float | None = None
    eco_mode: bool = False  # <--- True if dGPU is powered off (Windows Eco Mode)
    gpus: list[GpuInfo] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.gpus and (self.gpu_temp is None and self.gpu_fan is None):
            # Prefer discrete GPU for legacy top-level fields if available
            primary_gpu = next((g for g in self.gpus if g.is_igpu is False), self.gpus[0])
            object.__setattr__(self, "gpu_temp", primary_gpu.temperature_c)
            object.__setattr__(self, "gpu_fan", primary_gpu.fan_speed_pct)
            object.__setattr__(self, "gpu_usage", primary_gpu.utilization_pct)
            object.__setattr__(self, "gpu_power_watts", primary_gpu.power_w)

@dataclass(frozen=True)
class DiskIOSnapshot:
    device: str | None
    read_bps: float | None
    write_bps: float | None

@dataclass(frozen=True)
class DiskSpaceSnapshot:
    total_bytes: int | None
    used_bytes: int | None
    free_bytes: int | None
    percent: float | None
    device: str | None = None
    

@dataclass(frozen=True, slots=True)
class NetworkSnapshot:
    # 1. Core Metadata
    interface: str
    status: str | None = None
    timestamp: float | None = None

    # 2. Throughput Rates (bits per second)
    download_bps: float | None = None
    upload_bps: float | None = None

    # 3. Cumulative Counters (bytes/packets)
    rx_bytes: int | None = None
    tx_bytes: int | None = None
    rx_packets: int | None = None
    tx_packets: int | None = None
    total_bytes: int | None = None

    # 4. Connection Quality (None = timeout/unreachable/unsupported)
    latency_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float | None = None

    # 5. Interface Health
    rx_errors: int | None = None
    tx_errors: int | None = None
    rx_drops: int | None = None
    tx_drops: int | None = None

    # 6. Addressing (None = disconnected/unsupported)
    device_ip: str | None = None
    device_mac: str | None = None
    router_ip: str | None = None
    router_mac: str | None = None

    # 7. Wi-Fi SSID (None = disconnected/unsupported)
    ssid: str | None = None
    location_denied: bool = False
    signal_strength: int | None = None

    def __post_init__(self) -> None:
        if self.total_bytes is None and (self.rx_bytes is not None or self.tx_bytes is not None):
            object.__setattr__(self, "total_bytes", (self.rx_bytes or 0) + (self.tx_bytes or 0))
