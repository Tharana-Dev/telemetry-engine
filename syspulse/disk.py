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

_GetLogicalDriveStringsW = _kernel32.GetLogicalDriveStringsW
_GetLogicalDriveStringsW.argtypes = [wintypes.DWORD, wintypes.LPWSTR]
_GetLogicalDriveStringsW.restype = wintypes.DWORD


def list_drives() -> list[str]:
    """Return a list of active logical drive root paths (e.g., ['C:\\', 'D:\\'])."""
    length = _GetLogicalDriveStringsW(0, None)
    if length == 0:
        raise ctypes.WinError(ctypes.get_last_error())

    buf = ctypes.create_unicode_buffer(length)
    result = _GetLogicalDriveStringsW(length, buf)
    if result == 0:
        raise ctypes.WinError(ctypes.get_last_error())

    # Buffer contains null-separated strings ending with a double null
    raw = ctypes.wstring_at(buf, result)
    return [drive for drive in raw.split("\x00") if drive]


def disk_usage(path: str = "C:\\") -> dict:
    """Return disk space metrics in bytes and usage percentage for a given path."""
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


def all_disks() -> list[dict]:
    """Collect disk usage across all accessible logical drives."""
    disks = []
    for drive in list_drives():
        try:
            disks.append(disk_usage(drive))
        except OSError:
            # Skips unready removable media (WinError 21), access denied (WinError 5), etc.
            continue
    return disks


if __name__ == "__main__":
    for disk in all_disks():
        print(disk)
