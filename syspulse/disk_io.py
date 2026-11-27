import os
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from .utils import INVALID_HANDLE_VALUE, load_dll, WinHandle

@dataclass(frozen=True, slots=True)
class DiskIO:
    primary_disk: str #can't be none
    other_disks : list[str] | None = None
    read_bps : list[float] | None = None
    write_bps : list[float] | None = None

_pdh = load_dll("pdh.dll")

_PdhOpenQueryW = _pdh.PdhOpenQueryW
_PdhOpenQueryW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(wintypes.HANDLE)
]
_PdhOpenQueryW.restype = ctypes.c_uint32

_PdhAddEnglishCounterW  = _pdh.PdhAddEnglishCounterW 
_PdhAddEnglishCounterW.argtypes = [
    wintypes.HANDLE,
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(wintypes.HANDLE)
]
_PdhAddEnglishCounterW.restype = wintypes.LONG

_PdhCollectQueryData = _pdh.PdhCollectQueryData 
_PdhCollectQueryData.argtypes = [
    wintypes.HANDLE
]
_PdhCollectQueryData.restype = wintypes.LONG

_PdhCloseQuery = _pdh.PdhCloseQuery
_PdhCloseQuery.argtypes = [
    wintypes.HANDLE
]
_PdhCloseQuery.restype = wintypes.LONG

_PdhGetFormattedCounterArrayW = _pdh.PdhGetFormattedCounterArrayW
_PdhGetFormattedCounterArrayW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID
]
_PdhGetFormattedCounterArrayW.restype = wintypes.LONG

class PDH_FMT_COUNTERVALUE_UNION(ctypes.Union):
    _fields_ = [
        ("longValue", wintypes.LONG),
        ("doubleValue", ctypes.c_double),
        ("largeValue", ctypes.c_longlong),
        ("AnsiStringValue", wintypes.LPCSTR),
        ("WideStringValue", wintypes.LPCWSTR),      
    ]

class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [
        ("CStatus", wintypes.DWORD),
        ("union", PDH_FMT_COUNTERVALUE_UNION),
    ] 

class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [
        ("szName", wintypes.LPWSTR),
        ("FmtValue", PDH_FMT_COUNTERVALUE),
    ]

ERROR_SUCCESS = 0x00000000                  # Call succeeded
PDH_CSTATUS_VALID_DATA = 0x00000000         # Counter value is valid
PDH_CSTATUS_NEW_DATA = 0x00000001           # Counter value is valid & newly updated

PDH_FMT_DOUBLE = 0x00000200                 # Format values as 64-bit float (c_double)
PDH_MORE_DATA = 0x800007D2                  # Expected Call #1 code: buf_size updated

# Transient single-tick warnings (0x800007xx) — safe to skip the tick, NOT fatal
PDH_CSTATUS_NO_INSTANCE = 0x800007D1        # Wildcard matched 0 instances right now
PDH_RETRY = 0x800007D4                      # Retry on next sample
PDH_NO_DATA = 0x800007D5                    # No data yet (e.g., before baseline)
PDH_CALC_NEGATIVE_DENOMINATOR = 0x800007D6  # Counter reset / negative denominator
PDH_CALC_NEGATIVE_TIMEBASE = 0x800007D7     # Counter reset / negative timebase
PDH_CALC_NEGATIVE_VALUE = 0x800007D8        # Negative delta (e.g., USB unplugged mid-tick)

TRANSIENT_PDH_WARNINGS = (
    PDH_CSTATUS_NO_INSTANCE,
    PDH_RETRY,
    PDH_NO_DATA,
    PDH_CALC_NEGATIVE_DENOMINATOR,
    PDH_CALC_NEGATIVE_TIMEBASE,
    PDH_CALC_NEGATIVE_VALUE,
)
VALID_CSTATUS = (PDH_CSTATUS_VALID_DATA, PDH_CSTATUS_NEW_DATA)

DISK_READ_PATH = r"\LogicalDisk(*)\Disk Read Bytes/sec"
DISK_WRITE_PATH = r"\LogicalDisk(*)\Disk Write Bytes/sec"

class DiskMonitor:
    def __init__(self):
        self.primary_device = os.environ.get("SystemDrive", "C:").upper()
        self._query_handle: WinHandle | None = None
        self._pdh_baselined : bool = False
        self._read_counter = wintypes.HANDLE()
        self._write_counter = wintypes.HANDLE()

        self._init_pdh_query()
        
    def _init_pdh_query(self):
        raw_query = wintypes.HANDLE()
        status = _PdhOpenQueryW(None, 0, ctypes.byref(raw_query))
        if status != ERROR_SUCCESS:
            raise OSError(f"PdhOpenQueryW failed: {hex(status & 0xFFFFFFFF)}")

        self._query_handle = WinHandle(raw_query, _PdhCloseQuery)

        try:
            r_status = _PdhAddEnglishCounterW(
                self._query_handle.handle,
                DISK_READ_PATH,
                0,
                ctypes.byref(self._read_counter)
            )

            if r_status != ERROR_SUCCESS:
                raise OSError(f"Failed adding read counter: {hex(r_status & 0xFFFFFFFF)}")

            w_status = _PdhAddEnglishCounterW(
                self._query_handle.handle,
                DISK_WRITE_PATH,
                0,
                ctypes.byref(self._write_counter)
            )

            if w_status != ERROR_SUCCESS:
                raise OSError(f"Failed adding write counter: {hex(w_status & 0xFFFFFFFF)}")
        except Exception:
            self.close()
            raise

    def _read_counter_array(self, counter: wintypes.HANDLE) -> dict[str, float]:
        buf_size = wintypes.DWORD(0)
        item_count = wintypes.DWORD(0)

        call1 = _PdhGetFormattedCounterArrayW(
            counter,
            PDH_FMT_DOUBLE,
            ctypes.byref(buf_size),
            ctypes.byref(item_count),
            None,
        )

        status_u32 = call1 & 0xFFFFFFFF
        if status_u32 == ERROR_SUCCESS or status_u32 in TRANSIENT_PDH_WARNINGS:
            return {}
        if status_u32 != PDH_MORE_DATA:
            raise OSError(f"PdhGetFormattedCounterArrayW size query failed: 0x{status_u32:08X}")

        raw_buf = ctypes.create_string_buffer(buf_size.value)
        call2 = _PdhGetFormattedCounterArrayW(
            counter,
            PDH_FMT_DOUBLE,
            ctypes.byref(buf_size),
            ctypes.byref(item_count),
            raw_buf,
        )

        status2_u32 = call2 & 0xFFFFFFFF
        if status2_u32 in TRANSIENT_PDH_WARNINGS or status2_u32 == PDH_MORE_DATA:
            return {}
        if status2_u32 != ERROR_SUCCESS:
            raise OSError(f"PdhGetFormattedCounterArrayW data fetch failed: 0x{status2_u32:08X}")

        items = ctypes.cast(raw_buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W))
        results: dict[str, float] = {}
        for i in range(item_count.value):
            item = items[i]
            if not item.szName or ":" not in item.szName:
                continue
            if (item.FmtValue.CStatus & 0xFFFFFFFF) not in VALID_CSTATUS:
                continue
            results[item.szName.upper()] = max(0.0, item.FmtValue.doubleValue)
        return results

    def get_io_snapshot(self) -> DiskIO | None:
        if self._query_handle is None:
            raise RuntimeError("DiskMonitor query is closed")

        status = _PdhCollectQueryData(self._query_handle.handle)
        status_u32 = status & 0xFFFFFFFF
        if status_u32 in TRANSIENT_PDH_WARNINGS:
            return None
        if status_u32 != ERROR_SUCCESS:
            raise OSError(f"PdhCollectQueryData failed: 0x{status_u32:08X}")

        # Tick 0: Capture baseline and return None
        if not self._pdh_baselined:
            self._pdh_baselined = True
            return None

        reads = self._read_counter_array(self._read_counter)
        writes = self._read_counter_array(self._write_counter)

        # Skip tick if either counter hit a transient hotplug/unplug warning
        if not reads or not writes:
            return None

        others = sorted(d for d in (reads.keys() | writes.keys()) if d != self.primary_device)
        all_drives = [self.primary_device, *others]

        return DiskIO(
            primary_disk=self.primary_device,
            other_disks=others if others else None,
            read_bps=[reads.get(d, 0.0) for d in all_drives],
            write_bps=[writes.get(d, 0.0) for d in all_drives],
        )


    def close(self) -> None:
        if self._query_handle is not None:
            self._query_handle.close()
            self._query_handle = None

    def __enter__(self) -> "DiskMonitor":
        return self

    def __exit__(self, *args) -> None:
        self.close()

if __name__ == "__main__":
    import time

    with DiskMonitor() as monitor:
        print("Baseline:", monitor.get_io_snapshot())
        try:
            while True:
                time.sleep(1.0)
                print(monitor.get_io_snapshot())
        except KeyboardInterrupt:
            print("\nStopped.")
