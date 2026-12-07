import ctypes

from engine.logger import logger
from engine.models import GpuInfo, ThermalSnapshot
from syspulse.gpu import GpuMonitor
from syspulse.hardware import build_hardware_info


class UniversalThermalSampler:
    def __init__(self) -> None:
        # 1. Cache static hardware info once at startup
        hw = build_hardware_info()
        self._cpu_vendor = hw.cpu_vendor or "Unknown"
        self._cpu_name = hw.cpu_name
        self._cpu_speed_mhz = hw.cpu_base_speed_mhz
        self._igpu_name = hw.igpu_name

        vendor = (hw.board_vendor or "").strip()
        model = (hw.board_model or "").strip()
        self._board_vendor = f"{vendor} {model}".strip() or None

        # 2. Initialize universal GPU + Thermal Zone monitor (PDH + NVML)
        self._gpu_monitor = GpuMonitor()
        self._cpu_temp_max: float | None = None

    def get_thermal_snapshot(self) -> ThermalSnapshot:
        gpu_snap = self._gpu_monitor.snapshot()

        # 1. Map per-GPU metrics to GpuInfo
        gpus: list[GpuInfo] = []
        for idx, m in enumerate(gpu_snap.gpus):
            power_w = round(m.power_w, 2) if m.power_w is not None else None
            if power_w is not None and power_w > 250.0:
                power_w = None

            gpus.append(
                GpuInfo(
                    index=idx,
                    name=m.name,
                    vendor=m.vendor,
                    is_igpu=m.is_igpu,
                    temperature_c=round(m.temperature_c, 1) if m.temperature_c is not None else None,
                    utilization_pct=round(m.utilization_pct) if m.utilization_pct is not None else None,
                    eng_3d_pct=round(m.eng_3d_pct, 1) if m.eng_3d_pct is not None else None,
                    eng_video_decode_pct=(
                        round(m.eng_video_decode_pct, 1)
                        if m.eng_video_decode_pct is not None
                        else None
                    ),
                    vram_used_mb=round(m.vram_used_mb, 1) if m.vram_used_mb is not None else None,
                    vram_total_mb=round(m.vram_total_mb, 1) if m.vram_total_mb is not None else None,
                    shared_mem_used_mb=(
                        round(m.shared_mem_used_mb, 1)
                        if m.shared_mem_used_mb is not None
                        else None
                    ),
                    power_w=power_w,
                    fan_speed_pct=m.fan_speed_pct,
                    core_clock_mhz=m.core_clock_mhz,
                    mem_clock_mhz=m.mem_clock_mhz,
                    error=m.error,
                )
            )

        # 2. Extract PDH ACPI CPU temperature & update session peak
        cpu_temp = round(gpu_snap.cpu_temp_c, 1) if gpu_snap.cpu_temp_c is not None else None
        if cpu_temp is not None:
            if self._cpu_temp_max is None or cpu_temp > self._cpu_temp_max:
                self._cpu_temp_max = cpu_temp

        sensor_available = cpu_temp is not None or gpu_snap.gpu_available
        sensor_error = None if sensor_available else "No thermal or GPU sensors available"

        # 3. Construct the Snapshot
        return ThermalSnapshot(
            cpu_temp=cpu_temp,
            cpu_temp_max=self._cpu_temp_max,
            system_fans=None,
            gpus=gpus,
            gpu_available=gpu_snap.gpu_available,
            eco_mode=gpu_snap.eco_mode,
            sensor_available=sensor_available,
            sensor_error=sensor_error,
            cpu_vendor=self._cpu_vendor,
            cpu_name=self._cpu_name,
            cpu_base_speed_mhz=self._cpu_speed_mhz,
            board_vendor=self._board_vendor,
            igpu_name=self._igpu_name,
        )

    def close(self) -> None:
        self._gpu_monitor.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False