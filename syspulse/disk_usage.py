import ctypes
from ctypes import wintypes

from .utils import load_dll

_kernel32 = load_dll("kernel32.dll")
_GetDiskFreeSpaceExW = _kernel32.GetDiskFreeSpaceExW
_GetDiskFreeSpaceExW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(ctypes.c_uint64),
    ctypes.POINTER(ctypes.c_uint64),
    ctypes.POINTER(ctypes.c_uint64),
]
_GetDiskFreeSpaceExW.restype = wintypes.BOOL


def disk_usage(path: str = "C:\\") -> dict:
    avail = ctypes.c_uint64(0)
    total = ctypes.c_uint64(0)
    free = ctypes.c_uint64(0)

    try:
        disk_data = _GetDiskFreeSpaceExW(
            path, ctypes.byref(avail), ctypes.byref(total), ctypes.byref(free)
        )

        if not disk_data:
            raise ctypes.WinError(ctypes.get_last_error())

    except OSError as e:
        if e.filename is None:
            e.filename = path
        raise

    used = total.value - free.value
    percent = 0.0 if total.value == 0 else round((used / total.value) * 100.0, 2)

    return {
        "path": path,
        "total": total.value,
        "used": used,
        "free": free.value,
        "percent": percent,
    }


if __name__ == "__main__":
    for drive in ("C:\\", "Z:\\"):
        try:
            print(disk_usage(drive))
        except OSError as e:
            print(f"Error checking '{drive}': {e} (WinError {e.winerror})")
