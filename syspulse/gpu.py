import ctypes
import json
import os
import re
import time
from ctypes import wintypes
from dataclasses import asdict, dataclass

from .hardware import build_hardware_info
from .utils import WinHandle, load_dll

NVML_SUCCESS = 0
NVML_ERROR_NOT_SUPPORTED = 3
NVML_ERROR_NO_PERMISSION = 4
NVML_ERROR_DRIVER_NOT_LOADED = 9

NVML_DEVICE_NAME_BUFFER_SIZE = 96
NVML_TEMPERATURE_GPU = 0  # GPU core temperature sensor (°C)
NVML_CLOCK_GRAPHICS = 0   # GPU core clock (MHz)
NVML_CLOCK_MEM = 2        # VRAM memory clock (MHz)

# --- PDH Constants & Structs ---
GPU_ENGINE_UTIL_PATH = r"\GPU Engine(*)\Utilization Percentage"
GPU_MEM_DEDICATED_PATH = r"\GPU Adapter Memory(*)\Dedicated Usage"
GPU_MEM_SHARED_PATH = r"\GPU Adapter Memory(*)\Shared Usage"
THERMAL_ZONE_TEMP_PATH = r"\Thermal Zone Information(*)\Temperature"

ERROR_SUCCESS = 0x00000000
PDH_CSTATUS_VALID_DATA = 0x00000000
PDH_CSTATUS_NEW_DATA = 0x00000001
PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2
TRANSIENT_PDH_WARNINGS = (
    0x800007D1,
    0x800007D4,
    0x800007D5,
    0x800007D6,
    0x800007D7,
    0x800007D8,
)

@dataclass(frozen=True, slots=True)
class GpuMetrics:
    """Live per-GPU telemetry — polled every tick."""

    name: str
    vendor: str
    is_igpu: bool

    # Live utilization & engines (Universal via PDH)
    utilization_pct: float | None = None
    eng_3d_pct: float | None = None
    eng_video_decode_pct: float | None = None

    # Memory pools (MB)
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    shared_mem_used_mb: float | None = None

    # Dedicated hardware sensors (NVIDIA via NVML; None on iGPU/laptops without fan sensors)
    temperature_c: float | None = None
    power_w: float | None = None
    fan_speed_pct: int | None = None
    core_clock_mhz: int | None = None
    mem_clock_mhz: int | None = None

    error: str | None = None


@dataclass(frozen=True, slots=True)
class GpuSnapshot:
    """Container returned by GpuMonitor.snapshot()."""

    gpus: tuple[GpuMetrics, ...] = ()
    gpu_available: bool = False
    eco_mode: bool = False  # True if discrete GPU is powered off in Eco Mode
    cpu_temp_c: float | None = None

class nvmlUtilization_t(ctypes.Structure):
    _fields_ = [
        ("gpu", ctypes.c_uint),
        ("memory", ctypes.c_uint),
    ]


class nvmlMemory_t(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_uint64),
        ("free", ctypes.c_uint64),
        ("used", ctypes.c_uint64),
    ]

class _PDH_VALUE_UNION(ctypes.Union):
    _fields_ = [
        ("longValue", wintypes.LONG),
        ("doubleValue", ctypes.c_double),
        ("largeValue", ctypes.c_int64),
        ("AnsiStringValue", wintypes.LPCSTR),
        ("WideStringValue", wintypes.LPCWSTR),
    ]

class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("CStatus", wintypes.DWORD),
        ("u", _PDH_VALUE_UNION),
    ]

class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [
        ("szName", wintypes.LPWSTR),
        ("FmtValue", PDH_FMT_COUNTERVALUE),
    ]


def _load_nvml() -> ctypes.CDLL | None:
    paths = [
        "nvml.dll",
        os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "NVIDIA Corporation",
            "NVSMI",
            "nvml.dll",
        ),
    ]
    nvml = None
    for path in paths:
        try:
            nvml = ctypes.CDLL(path)
            break
        except OSError:
            continue

    if not nvml:
        return None

    signatures = [
        ("nvmlInit_v2", [], ctypes.c_int),
        ("nvmlShutdown", [], ctypes.c_int),
        ("nvmlErrorString", [ctypes.c_int], ctypes.c_char_p),
        ("nvmlDeviceGetCount_v2", [ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        ("nvmlDeviceGetHandleByIndex_v2", [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)], ctypes.c_int),
        ("nvmlDeviceGetName", [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint], ctypes.c_int),
        ("nvmlDeviceGetTemperature", [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        ("nvmlDeviceGetPowerUsage", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        ("nvmlDeviceGetFanSpeed", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        ("nvmlDeviceGetClockInfo", [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        ("nvmlDeviceGetUtilizationRates", [ctypes.c_void_p, ctypes.POINTER(nvmlUtilization_t)], ctypes.c_int),
        ("nvmlDeviceGetMemoryInfo", [ctypes.c_void_p, ctypes.POINTER(nvmlMemory_t)], ctypes.c_int),
    ]

    for name, argtypes, restype in signatures:
        fn = getattr(nvml, name)
        fn.argtypes = argtypes
        fn.restype = restype

    return nvml

_nvml = _load_nvml()

class _NvmlManager:
    def __init__(self):
        self.nvml = _nvml
        
    def _get_sensors(self, gpu_handle: ctypes.c_void_p) -> dict[str, int | float | None]:
        single_sensors = [
            ("temperature_c", self.nvml.nvmlDeviceGetTemperature, (NVML_TEMPERATURE_GPU,), lambda v: v),
            ("power_w", self.nvml.nvmlDeviceGetPowerUsage, (), lambda v: round(v / 1000.0, 1)),
            ("fan_pct", self.nvml.nvmlDeviceGetFanSpeed, (), lambda v: v),
            ("core_clock_mhz", self.nvml.nvmlDeviceGetClockInfo, (NVML_CLOCK_GRAPHICS,), lambda v: v),
            ("mem_clock_mhz", self.nvml.nvmlDeviceGetClockInfo, (NVML_CLOCK_MEM,), lambda v: v),
        ]

        metrics: dict[str, int | float | None] = {}

        for key, func, args, transform in single_sensors:
            val = ctypes.c_uint(0)
            status = func(gpu_handle, *args, ctypes.byref(val))
            metrics[key] = transform(val.value) if status == NVML_SUCCESS else None

        util = nvmlUtilization_t()
        if self.nvml.nvmlDeviceGetUtilizationRates(gpu_handle, ctypes.byref(util)) == NVML_SUCCESS:
            metrics["gpu_util_pct"] = util.gpu
            metrics["mem_util_pct"] = util.memory
        else:
            metrics["gpu_util_pct"] = None
            metrics["mem_util_pct"] = None

        mem = nvmlMemory_t()
        if self.nvml.nvmlDeviceGetMemoryInfo(gpu_handle, ctypes.byref(mem)) == NVML_SUCCESS:
            metrics["vram_used_mb"] = mem.used // (1024 * 1024)
            metrics["vram_total_mb"] = mem.total // (1024 * 1024)
        else:
            metrics["vram_used_mb"] = None
            metrics["vram_total_mb"] = None

        return metrics

    def _shutdown(self):
        if self.nvml is not None:
            self.nvml.nvmlShutdown()

class GpuMonitor:
    def __init__(self):
        self._hardware = build_hardware_info()
        self._gpus_by_tag = {g.pdh_tag: g for g in self._hardware.gpus}

        # Load PDH DLL
        self._pdh = load_dll("pdh.dll")
        self._pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
        self._pdh.PdhOpenQueryW.restype = wintypes.LONG

        self._pdh.PdhAddEnglishCounterW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)]
        self._pdh.PdhAddEnglishCounterW.restype = wintypes.LONG

        self._pdh.PdhCloseQuery.argtypes = [wintypes.HANDLE]
        self._pdh.PdhCloseQuery.restype = wintypes.LONG

        self._pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
        self._pdh.PdhCollectQueryData.restype = wintypes.LONG

        self._pdh.PdhGetFormattedCounterArrayW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID
        ]
        self._pdh.PdhGetFormattedCounterArrayW.restype = wintypes.LONG

        # Open PDH Query & Add 3 Counters
        query = wintypes.HANDLE()
        if self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != ERROR_SUCCESS:
            raise RuntimeError("Failed to open PDH query for GPUs")
        
        self._query_handle = WinHandle(query, self._pdh.PdhCloseQuery)
        
        self._c_eng = wintypes.HANDLE()
        self._c_ded = wintypes.HANDLE()
        self._c_shr = wintypes.HANDLE()
        self._c_temp = wintypes.HANDLE()

        self._pdh.PdhAddEnglishCounterW(self._query_handle.handle, GPU_ENGINE_UTIL_PATH, 0, ctypes.byref(self._c_eng))
        self._pdh.PdhAddEnglishCounterW(self._query_handle.handle, GPU_MEM_DEDICATED_PATH, 0, ctypes.byref(self._c_ded))
        self._pdh.PdhAddEnglishCounterW(self._query_handle.handle, GPU_MEM_SHARED_PATH, 0, ctypes.byref(self._c_shr))
        self._pdh.PdhAddEnglishCounterW(self._query_handle.handle, THERMAL_ZONE_TEMP_PATH, 0, ctypes.byref(self._c_temp))

        # Baseline snapshot
        self._pdh.PdhCollectQueryData(self._query_handle.handle)

        # NVML Manager
        self._nvml_mgr = _NvmlManager()
        self._nvml_initialized = False
        try:
            if self._nvml_mgr.nvml:
                status = self._nvml_mgr.nvml.nvmlInit_v2()
                if status == NVML_SUCCESS:
                    self._nvml_initialized = True
        except Exception:  # noqa: BLE001, S110
            pass

        self._last_rescan_time = time.monotonic()


    def _read_counter_array(self, counter: wintypes.HANDLE) -> list[tuple[str, float]]:
        buf_size = wintypes.DWORD(0)
        item_count = wintypes.DWORD(0)

        call1 = self._pdh.PdhGetFormattedCounterArrayW(
            counter, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), None
        )
        if (call1 & 0xFFFFFFFF) in TRANSIENT_PDH_WARNINGS or (call1 & 0xFFFFFFFF) == ERROR_SUCCESS:
            return []

        raw_buf = ctypes.create_string_buffer(buf_size.value)
        call2 = self._pdh.PdhGetFormattedCounterArrayW(
            counter, PDH_FMT_DOUBLE, ctypes.byref(buf_size), ctypes.byref(item_count), raw_buf
        )
        if (call2 & 0xFFFFFFFF) in TRANSIENT_PDH_WARNINGS or call2 != ERROR_SUCCESS:
            return []

        items = ctypes.cast(raw_buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W))
        results = []
        for i in range(item_count.value):
            item = items[i]
            if not item.szName:
                continue
            if item.FmtValue.CStatus not in (PDH_CSTATUS_VALID_DATA, PDH_CSTATUS_NEW_DATA):
                continue
            results.append((item.szName, max(0.0, item.FmtValue.doubleValue)))
        return results

    def snapshot(self) -> GpuSnapshot:
        # Re-probe DXGI & NVML every 3s if dGPU was powered off (Eco -> Standard hot-switch)
        has_dgpu = any(not g.is_igpu for g in self._hardware.gpus)
        now = time.monotonic()
        if (not has_dgpu or not self._nvml_initialized) and (now - self._last_rescan_time >= 3.0):
            self._last_rescan_time = now
            self._hardware = build_hardware_info()
            self._gpus_by_tag = {g.pdh_tag: g for g in self._hardware.gpus}

            if not self._nvml_initialized and self._nvml_mgr.nvml:
                try:
                    if self._nvml_mgr.nvml.nvmlInit_v2() == NVML_SUCCESS:
                        self._nvml_initialized = True
                except Exception:  # noqa: BLE001, S110
                    pass

        if not self._hardware.gpus:
            return GpuSnapshot(gpu_available=False)

        # 1. Collect PDH Data
        status = self._pdh.PdhCollectQueryData(self._query_handle.handle)
        engine_raw = self._read_counter_array(self._c_eng) if status == ERROR_SUCCESS else []
        ded_raw = self._read_counter_array(self._c_ded) if status == ERROR_SUCCESS else []
        shr_raw = self._read_counter_array(self._c_shr) if status == ERROR_SUCCESS else []
        temp_raw = self._read_counter_array(self._c_temp) if status == ERROR_SUCCESS else []

        # Parse ACPI Thermal Zone Temperatures (Kelvin -> Celsius)
        temps = [
            round(val - 273.15, 1)
            for _, val in temp_raw
            if 0.0 < (val - 273.15) < 130.0
        ]
        cpu_temp_c = max(temps, default=None)

        # Parse Engine % per LUID
        engine_totals: dict[str, dict[str, float]] = {}
        for name, val in engine_raw:
            match = re.search(r"(luid_0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)", name)
            if not match:
                continue
            luid = match.group(1).lower()
            engtype = name.split("engtype_")[-1] if "engtype_" in name else "unknown"
            
            if luid not in engine_totals:
                engine_totals[luid] = {}
            engine_totals[luid][engtype] = engine_totals[luid].get(engtype, 0.0) + val

        # Cap engine sums at 100%
        for luid, value in engine_totals.items():
            for eng in value:
                value[eng] = min(100.0, value[eng])

        # Parse Dedicated & Shared Memory (MB) per LUID
        ded_mb_map: dict[str, float] = {}
        for name, val_bytes in ded_raw:
            match = re.search(r"(luid_0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)", name)
            if match:
                ded_mb_map[match.group(1).lower()] = val_bytes / (1024 * 1024)

        shr_mb_map: dict[str, float] = {}
        for name, val_bytes in shr_raw:
            match = re.search(r"(luid_0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)", name)
            if match:
                shr_mb_map[match.group(1).lower()] = val_bytes / (1024 * 1024)

        # 2. Get NVIDIA NVML metrics if available
        nvml_gpus = {}
        if self._nvml_initialized and self._nvml_mgr.nvml:
            try:
                count = ctypes.c_uint(0)
                if self._nvml_mgr.nvml.nvmlDeviceGetCount_v2(ctypes.byref(count)) == NVML_SUCCESS and count.value > 0:
                    for i in range(count.value):
                        handle = ctypes.c_void_p()
                        if self._nvml_mgr.nvml.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(handle)) == NVML_SUCCESS:
                            nvml_gpus[i] = self._nvml_mgr._get_sensors(handle)
                else:
                    # dGPU was powered off mid-session (Standard -> Eco)
                    self._nvml_mgr.nvml.nvmlShutdown()
                    self._nvml_initialized = False
                    self._hardware = build_hardware_info()
                    self._gpus_by_tag = {g.pdh_tag: g for g in self._hardware.gpus}
            except Exception:  # noqa: BLE001
                self._nvml_initialized = False

        # 3. Build GpuMetrics for each static GPU found by hardware.py
        metrics_list = []
        nvidia_idx = 0

        for gpu_dev in self._hardware.gpus:
            luid = gpu_dev.pdh_tag.lower()
            engines = engine_totals.get(luid, {})
            util_pct = max(engines.values(), default=0.0) if engines else None
            
            vram_used = ded_mb_map.get(luid)
            shared_used = shr_mb_map.get(luid)

            temp, power, fan, core_clk, mem_clk = None, None, None, None, None

            # If NVIDIA, merge live NVML sensors
            if "NVIDIA" in gpu_dev.vendor.upper() and nvidia_idx in nvml_gpus:
                n_metrics = nvml_gpus[nvidia_idx]
                temp = n_metrics.get("temperature_c")
                power = n_metrics.get("power_w")
                fan = n_metrics.get("fan_pct")
                core_clk = n_metrics.get("core_clock_mhz")
                mem_clk = n_metrics.get("mem_clock_mhz")
                if n_metrics.get("gpu_util_pct") is not None:
                    util_pct = float(n_metrics["gpu_util_pct"])
                if n_metrics.get("vram_used_mb") is not None:
                    vram_used = float(n_metrics["vram_used_mb"])
                nvidia_idx += 1

            metrics_list.append(
                GpuMetrics(
                    name=gpu_dev.name,
                    vendor=gpu_dev.vendor,
                    is_igpu=gpu_dev.is_igpu,
                    utilization_pct=util_pct,
                    eng_3d_pct=engines.get("3D"),
                    eng_video_decode_pct=engines.get("VideoDecode"),
                    vram_used_mb=vram_used,
                    vram_total_mb=float(gpu_dev.vram_total_mb),
                    shared_mem_used_mb=shared_used,
                    temperature_c=temp,
                    power_w=power,
                    fan_speed_pct=fan,
                    core_clock_mhz=core_clk,
                    mem_clock_mhz=mem_clk,
                )
            )

        # Check if nvml.dll is present on disk, but we failed to initialize it (Eco Mode / powered off)
        has_nvml_dll = _load_nvml() is not None
        eco_mode = bool(has_nvml_dll and not self._nvml_initialized)
        
        return GpuSnapshot(
            gpus=tuple(metrics_list),
            gpu_available=bool(metrics_list),
            eco_mode=eco_mode,
            cpu_temp_c=cpu_temp_c,       
        )

    def close(self):
        if self._query_handle:
            self._query_handle.close()
        if self._nvml_initialized and self._nvml_mgr.nvml:
            try:
                self._nvml_mgr.nvml.nvmlShutdown()
            except Exception:  # noqa: BLE001, S110
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

if __name__ == "__main__":
    monitor = GpuMonitor()
    snapshot = monitor.snapshot()
    print(json.dumps(asdict(snapshot), indent=2))
    monitor.close()