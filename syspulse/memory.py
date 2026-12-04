"""Windows native virtual memory telemetry extraction using kernel32."""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

from .utils import load_dll


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64)
    ]

_k32 = load_dll("kernel32.dll")
_fun = _k32.GlobalMemoryStatusEx
_fun.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
_fun.restype = wintypes.BOOL
                 
def _get_raw_stats():
    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(stat)

    if not _fun(ctypes.byref(stat)):
        raise ctypes.WinError(ctypes.get_last_error())

    return stat

@dataclass(frozen=True, slots=True)
class VirtualMemoryStats:
    total: int
    available: int
    percent: float
    used: int
    free: int

def virtual_memory() -> VirtualMemoryStats:
    stat = _get_raw_stats()
    total = stat.ullTotalPhys
    avail = stat.ullAvailPhys
    used = total - avail
    percent = round((used / total) * 100, 1) if total else 0.0

    return VirtualMemoryStats(
        total=total,
        available=avail,
        percent=percent,
        used=used,
        free=avail,
    )

#SwapMemory To Be implemented
