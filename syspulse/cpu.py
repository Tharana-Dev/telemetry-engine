"""Windows native CPU telemetry extraction using kernel32, powrprof, and PDH."""

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

from .utils import WinHandle, load_dll

PROCESSOR_INFORMATION_CODE = 11
ERROR_SUCCESS_CODE = 0
PDH_FMT_DOUBLE = 0x00000200


class FILETIME(ctypes.Structure):
    """Win32 64-bit timestamp split into two 32-bit DWORD values (100ns intervals)."""

    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]

    def to_int(self) -> int:
        """Combine high and low 32-bit parts into a single 64-bit integer."""
        return (self.dwHighDateTime << 32) | self.dwLowDateTime


class _PROCESSOR_POWER_INFORMATION(ctypes.Structure):
    """Win32 per-core power and frequency metadata populated by CallNtPowerInformation."""

    _fields_ = [
        ("Number", wintypes.ULONG),
        ("MaxMhz", wintypes.ULONG),
        ("CurrentMhz", wintypes.ULONG),
        ("MhzLimit", wintypes.ULONG),
        ("MaxIdleState", wintypes.ULONG),
        ("CurrentIdleState", wintypes.ULONG),
    ]


class _PDH_FMT_COUNTERVALUE_UNION(ctypes.Union):
    """Shared memory union holding a formatted PDH counter value in its requested type."""

    _fields_ = [
        ("longValue", wintypes.LONG),
        ("doubleValue", ctypes.c_double),
        ("largeValue", ctypes.c_longlong),
        ("AnsiStringValue", wintypes.LPCSTR),
        ("WideStringValue", wintypes.LPCWSTR),
    ]


class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    """Formatted PDH counter result containing status validation and the union payload."""

    _anonymous_ = ("u",)
    _fields_ = [
        ("CStatus", wintypes.DWORD),
        ("u", _PDH_FMT_COUNTERVALUE_UNION),
    ]


_k32 = load_dll("kernel32.dll")
_get_system_times = _k32.GetSystemTimes
_get_system_times.argtypes = [
    ctypes.POINTER(FILETIME),
    ctypes.POINTER(FILETIME),
    ctypes.POINTER(FILETIME),
]
_get_system_times.restype = wintypes.BOOL

_pwprof = load_dll("powrprof.dll")
_call_nt_power_information = _pwprof.CallNtPowerInformation
_call_nt_power_information.argtypes = [
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.ULONG,
    wintypes.LPVOID,
    wintypes.ULONG,
]
_call_nt_power_information.restype = wintypes.LONG

_pdh = load_dll("pdh.dll")

_open_pdh_query = _pdh.PdhOpenQueryW
_open_pdh_query.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(wintypes.HANDLE),
]
_open_pdh_query.restype = wintypes.LONG

_close_pdh_query = _pdh.PdhCloseQuery
_close_pdh_query.argtypes = [wintypes.HANDLE]
_close_pdh_query.restype = wintypes.LONG

_pdh_english_counter = _pdh.PdhAddEnglishCounterW
_pdh_english_counter.argtypes = [
    wintypes.HANDLE,
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(wintypes.HANDLE),
]
_pdh_english_counter.restype = wintypes.LONG

_pdh_collect_query_data = _pdh.PdhCollectQueryData
_pdh_collect_query_data.argtypes = [wintypes.HANDLE]
_pdh_collect_query_data.restype = wintypes.LONG

_pdh_get_formatted_counter_value = _pdh.PdhGetFormattedCounterValue
_pdh_get_formatted_counter_value.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(PDH_FMT_COUNTERVALUE),
]
_pdh_get_formatted_counter_value.restype = wintypes.LONG


def _get_core_count() -> int:
    """Return the number of logical CPU cores, defaulting to 1 if unavailable."""
    return os.cpu_count() or 1


@dataclass(frozen=True, slots=True)
class CpuData:
    """Immutable snapshot of system-wide CPU utilization and clock speeds."""

    usage_pct: float | None = None
    base_freq: int | None = None
    current_freq_mhz: int | None = None


def _get_processor_base_freq() -> int:
    """Query nominal base clock speed (in MHz) across all logical cores via powrprof."""
    core_count = _get_core_count()
    pow_info_buffer = (_PROCESSOR_POWER_INFORMATION * core_count)()

    status = _call_nt_power_information(
        PROCESSOR_INFORMATION_CODE,
        None,
        0,
        ctypes.byref(pow_info_buffer),
        ctypes.sizeof(pow_info_buffer),
    )

    if status != 0:
        ntstatus_hex = f"0x{status & 0xFFFFFFFF:08X}"
        raise RuntimeError(
            f"CallNtPowerInformation failed with NTSTATUS {ntstatus_hex}"
        )

    base_freq = max((c.MaxMhz for c in pow_info_buffer), default=0)
    return base_freq


class ProcessorUsage:
    """Stateful delta sampler calculating system-wide CPU utilization via GetSystemTimes."""

    def __init__(self) -> None:
        """Initialize previous tick baselines and reusable FILETIME buffers."""
        self._prev_idle: int | None = None
        self._prev_kernel: int | None = None
        self._prev_user: int | None = None

        self._idle_time = FILETIME()
        self._kernel_time = FILETIME()
        self._user_time = FILETIME()

    def get_usage(self) -> float | None:
        """Sample system times and compute CPU usage percentage since the last call.

        Returns None on the initial baseline tick.
        """
        success = _get_system_times(
            ctypes.byref(self._idle_time),
            ctypes.byref(self._kernel_time),
            ctypes.byref(self._user_time),
        )

        if not success:
            raise ctypes.WinError(ctypes.get_last_error())

        idle = self._idle_time.to_int()
        kernel = self._kernel_time.to_int()
        user = self._user_time.to_int()

        if self._prev_idle is None:
            self._prev_idle = idle
            self._prev_kernel = kernel
            self._prev_user = user
            return None

        delta_idle = idle - self._prev_idle
        delta_kernel = kernel - self._prev_kernel
        delta_user = user - self._prev_user

        delta_total = delta_kernel + delta_user
        delta_busy = delta_total - delta_idle

        try:
            usage_pct = (delta_busy / delta_total) * 100.0
        except ZeroDivisionError:
            usage_pct = 0.0

        self._prev_idle = idle
        self._prev_kernel = kernel
        self._prev_user = user

        return usage_pct


class ProcessorLiveFreq:
    """Stateful PDH sampler calculating effective real-time CPU clock speed in MHz."""

    def __init__(self, base_mhz: int) -> None:
        """Open PDH query, register processor performance counter, and store base MHz."""
        self._pdh_baselined: bool = False
        self._query_handle: WinHandle | None = None
        self._perf_counter = wintypes.HANDLE()

        self.val = PDH_FMT_COUNTERVALUE()
        self._base_mhz = base_mhz
        self._init_pdh_query()

    def _init_pdh_query(self) -> None:
        """Create the PDH query handle and add the % Processor Performance counter."""
        query = wintypes.HANDLE()
        status = _open_pdh_query(None, 0, ctypes.byref(query))
        if status != ERROR_SUCCESS_CODE:
            raise RuntimeError(
                f"PdhOpenQueryW failed: 0x{status & 0xFFFFFFFF:08X}"
            )

        self._query_handle = WinHandle(query, _close_pdh_query)

        try:
            status = _pdh_english_counter(
                self._query_handle.handle,
                r"\Processor Information(_Total)\% Processor Performance",
                0,
                ctypes.byref(self._perf_counter),
            )
            if status != ERROR_SUCCESS_CODE:
                raise RuntimeError(
                    f"PdhAddEnglishCounterW failed: 0x{status & 0xFFFFFFFF:08X}"
                )
        except Exception:
            self.close()
            raise

    def get_live_speed(self) -> int | None:
        """Collect a PDH sample and compute effective MHz.

        Returns None on the initial baseline tick.
        """
        if not self._query_handle or not self._query_handle.handle:
            raise RuntimeError("PDH query handle is closed")

        status = _pdh_collect_query_data(self._query_handle.handle)
        if status != ERROR_SUCCESS_CODE:
            raise RuntimeError(
                f"PdhCollectQueryData failed: 0x{status & 0xFFFFFFFF:08X}"
            )

        if not self._pdh_baselined:
            self._pdh_baselined = True
            return None

        status = _pdh_get_formatted_counter_value(
            self._perf_counter, PDH_FMT_DOUBLE, None, ctypes.byref(self.val)
        )
        if status != ERROR_SUCCESS_CODE or self.val.CStatus != ERROR_SUCCESS_CODE:
            err = status if status != ERROR_SUCCESS_CODE else self.val.CStatus
            raise RuntimeError(
                f"PdhGetFormattedCounterValue failed: 0x{err & 0xFFFFFFFF:08X}"
            )

        return int(self._base_mhz * (self.val.doubleValue / 100.0))

    def close(self) -> None:
        """Close the underlying PDH query handle if open."""
        if self._query_handle:
            self._query_handle.close()

    def __enter__(self) -> "ProcessorLiveFreq":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


class CPUSnapshot:
    """Unified stateful CPU sampler combining utilization and clock frequency metrics."""

    def __init__(self) -> None:
        """Initialize usage delta tracking, static base speed, and PDH live frequency."""
        self.usage_sampler = ProcessorUsage()
        self.base_speed = _get_processor_base_freq()
        self.live_usage_sampler = ProcessorLiveFreq(self.base_speed)

    def snapshot(self) -> CpuData:
        """Collect and return a single consistent CpuData reading."""
        usage = self.usage_sampler.get_usage()
        live_freq = self.live_usage_sampler.get_live_speed()
        return CpuData(
            usage_pct=usage,
            base_freq=self.base_speed,
            current_freq_mhz=live_freq,
        )

    def close(self) -> None:
        """Release underlying OS handles held by sub-samplers."""
        self.live_usage_sampler.close()

    def __enter__(self) -> "CPUSnapshot":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False

if __name__ == "__main__":
    import time
    with CPUSnapshot() as snap:
        while True:
            try:
                print(snap.snapshot())
                time.sleep(1.0)
            except KeyboardInterrupt:
                print("Closing...")
                break
