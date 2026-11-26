"""Windows native battery telemetry extraction using powrprof, setupapi, and kernel32."""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import NamedTuple
from .utils import WinHandle, load_dll, INVALID_HANDLE_VALUE

@dataclass(frozen=True, slots=True)
class BatteryData:
    """Immutable snapshot of battery state, capacity, and hardware health."""

    present: bool = False

    # Live status & charge
    percent: float | None = None
    ac_online: bool | None = None
    charging: bool | None = None
    discharging: bool | None = None
    secs_left: int | None = None

    # Live electrical metrics (mW / mV)
    rate_mw: int | None = None
    remaining_capacity_mwh: int | None = None

    # Static hardware & health metrics
    designed_capacity_mwh: int | None = None
    full_charged_capacity_mwh: int | None = None
    health_pct: float | None = None
    cycle_count: int | None = None
    chemistry: str | None = None


class _PowrprofReading(NamedTuple):
    present: bool
    ac_online: bool
    charging: bool = False
    discharging: bool = False
    percent: float | None = None
    secs_left: int | None = None
    rate_mw: int | None = None
    remaining_capacity_mwh: int | None = None
    full_charged_capacity_mwh: int | None = None

class _SetupApiReading(NamedTuple):
  """Static battery hardware & health metrics returned via setupapi + DeviceIoControl."""

  designed_capacity_mwh: int | None = None
  full_charged_capacity_mwh: int | None = None
  health_pct: float | None = None
  cycle_count: int | None = None
  chemistry: str | None = None



SYSTEM_BATTERY_STATE_LEVEL = 5
BATTERY_UNKNOWN_CAPACITY = 0xFFFFFFFF
BATTERY_UNKNOWN_TIME = 0xFFFFFFFF
BATTERY_UNKNOWN_RATE = -2147483648  # 0x80000000 as signed LONG
BATTERY_GUID_COMPONENTS = (
    0x72631E54,
    0x78A4,
    0x11D0,
    (0xBC, 0xF7, 0x00, 0xAA, 0x00, 0xB7, 0xB3, 0x2A),
)
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x00000080
IOCTL_BATTERY_QUERY_TAG = 0x00294040
IOCTL_BATTERY_QUERY_INFORMATION = 0x00294044  # Driver command: query detailed battery info
BATTERY_INFORMATION_LEVEL = 0                 # Menu Item 0: static health, capacities, and cycles
ERROR_NO_MORE_ITEMS = 259
ERROR_INSUFFICIENT_BUFFER = 122

class _SYSTEM_BATTERY_STATE(ctypes.Structure):
    _fields_ = [
        ("AcOnline", wintypes.BOOLEAN),
        ("BatteryPresent", wintypes.BOOLEAN),
        ("Charging", wintypes.BOOLEAN),
        ("DisCharging", wintypes.BOOLEAN),
        ("Spare1", wintypes.BOOLEAN * 3),
        ("Tag", wintypes.BYTE),
        ("MaxCapacity", wintypes.DWORD),
        ("RemainingCapacity", wintypes.DWORD),
        ("Rate", wintypes.LONG),
        ("EstimatedTime", wintypes.DWORD),
        ("DefaultAlert1", wintypes.DWORD),
        ("DefaultAlert2", wintypes.DWORD),
    ]

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8)
    ]

class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_size_t)
    ]

class _SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("DevicePath", ctypes.c_wchar * 1)
    ]

class _BATTERY_QUERY_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BatteryTag", wintypes.ULONG),
        ("InformationLevel", ctypes.c_int),
        ("AtRate", wintypes.LONG),
    ]

class _BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Capabilities", wintypes.ULONG),
        ("Technology", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte * 3),
        ("Chemistry", ctypes.c_ubyte * 4),
        ("DesignedCapacity", wintypes.ULONG),
        ("FullChargedCapacity", wintypes.ULONG),
        ("DefaultAlert1", wintypes.ULONG),
        ("DefaultAlert2", wintypes.ULONG),
        ("CriticalBias", wintypes.ULONG),
        ("CycleCount", wintypes.ULONG),
    ]

_pwprof = load_dll("powrprof.dll")
CallNtPowerInformation = _pwprof.CallNtPowerInformation
CallNtPowerInformation.argtypes = [
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.ULONG,
    wintypes.LPVOID,
    wintypes.ULONG,
]
CallNtPowerInformation.restype = wintypes.LONG

_setupapi = load_dll("setupapi.dll")

_SetupDiGetClassDevsW = _setupapi.SetupDiGetClassDevsW
_SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
_SetupDiGetClassDevsW.restype = wintypes.HANDLE

_SetupDiEnumDeviceInterfaces = _setupapi.SetupDiEnumDeviceInterfaces
_SetupDiEnumDeviceInterfaces.argtypes = [wintypes.HANDLE, wintypes.LPVOID, ctypes.POINTER(_GUID), wintypes.DWORD, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)]
_SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL

_SetupDiDestroyDeviceInfoList = _setupapi.SetupDiDestroyDeviceInfoList
_SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
_SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

_SetupDiGetDeviceInterfaceDetailW = _setupapi.SetupDiGetDeviceInterfaceDetailW
_SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID,
]
_SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL

_kernel32 = load_dll("kernel32.dll")

_CloseHandle =  _kernel32.CloseHandle
_CloseHandle.argtypes = [wintypes.HANDLE]
_CloseHandle.restype = wintypes.BOOL

_CreateFileW = _kernel32.CreateFileW
_CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE
]
_CreateFileW.restype = wintypes.HANDLE

_DeviceIoControl = _kernel32.DeviceIoControl
_DeviceIoControl.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPVOID
]
_DeviceIoControl.restype = wintypes.BOOL

class BatteryFromPowrprof:
    def __init__(self) -> None:
        self._bat = _SYSTEM_BATTERY_STATE()

    def _get_data_from_powrprof(self) -> _PowrprofReading:
        status_code = CallNtPowerInformation(
            SYSTEM_BATTERY_STATE_LEVEL,
            None,
            0,
            ctypes.byref(self._bat),
            ctypes.sizeof(self._bat),
        )

        if status_code != 0:
            ntstatus_hex = f"0x{status_code & 0xFFFFFFFF:08X}"
            raise RuntimeError(
                f"CallNtPowerInformation failed with NTSTATUS {ntstatus_hex}"
            )

        ac_online = bool(self._bat.AcOnline)
        present = bool(self._bat.BatteryPresent)

        if not present:
            return _PowrprofReading(
                present=False,
                ac_online=ac_online,
            )

        max_cap = (
            None
            if self._bat.MaxCapacity == BATTERY_UNKNOWN_CAPACITY
            else self._bat.MaxCapacity
        )
        rem_cap = (
            None
            if self._bat.RemainingCapacity == BATTERY_UNKNOWN_CAPACITY
            else self._bat.RemainingCapacity
        )
        secs_left = (
            None
            if self._bat.EstimatedTime == BATTERY_UNKNOWN_TIME
            else self._bat.EstimatedTime
        )
        rate_mw = (
            None
            if self._bat.Rate in (BATTERY_UNKNOWN_RATE, -1)
            else self._bat.Rate
        )

        percent = None
        if max_cap and rem_cap is not None and max_cap > 0:
            percent = round((rem_cap / max_cap) * 100.0, 2)
            percent = 100.0 if percent > 100.0 else percent

        return _PowrprofReading(
            present=True,
            ac_online=ac_online,
            charging=bool(self._bat.Charging),
            discharging=bool(self._bat.DisCharging),
            percent=percent,
            secs_left=secs_left,
            rate_mw=rate_mw,
            remaining_capacity_mwh=rem_cap,
            full_charged_capacity_mwh=max_cap,
        )

def _read_setupapi() -> _SetupApiReading:
    GUID_DEVICE_BATTERY = _GUID(*BATTERY_GUID_COMPONENTS)

    hdev = _SetupDiGetClassDevsW(
        ctypes.byref(GUID_DEVICE_BATTERY),
        None,
        None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE,
    )

    if hdev == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    with WinHandle(hdev, _SetupDiDestroyDeviceInfoList) as dev_info:
        index = 0
        while True:
            did = _SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(did)

            ok = _SetupDiEnumDeviceInterfaces(
                dev_info,
                None,
                ctypes.byref(GUID_DEVICE_BATTERY),
                index,
                ctypes.byref(did),
            )
            index += 1

            if not ok:
                err = ctypes.get_last_error()
                if err == ERROR_NO_MORE_ITEMS:
                    break
                raise ctypes.WinError(err)

            req_size = wintypes.DWORD(0)
            call1 = _SetupDiGetDeviceInterfaceDetailW(
                dev_info,
                ctypes.byref(did),
                None,
                0,
                ctypes.byref(req_size),
                None,
            )

            if not call1:
                err = ctypes.get_last_error()
                if err != ERROR_INSUFFICIENT_BUFFER:
                    raise ctypes.WinError(err)

            raw_buf = ctypes.create_string_buffer(req_size.value)
            detail = ctypes.cast(
                raw_buf, ctypes.POINTER(_SP_DEVICE_INTERFACE_DETAIL_DATA_W)
            )
            detail.contents.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DETAIL_DATA_W)

            call2 = _SetupDiGetDeviceInterfaceDetailW(
                dev_info,
                ctypes.byref(did),
                raw_buf,
                req_size.value,
                ctypes.byref(req_size),
                None,
            )
            if not call2:
                raise ctypes.WinError(ctypes.get_last_error())

            device_path = ctypes.wstring_at(ctypes.addressof(raw_buf) + 4)

            handle = _CreateFileW(
                device_path,
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                FILE_ATTRIBUTE_NORMAL,
                None,
            )

            if handle == INVALID_HANDLE_VALUE:
                continue

            with WinHandle(handle, _CloseHandle) as bat_handle:
                wait = wintypes.DWORD(0)
                tag = wintypes.DWORD(0)
                bytes_ret = wintypes.DWORD(0)

                device_control = _DeviceIoControl(
                    bat_handle,
                    IOCTL_BATTERY_QUERY_TAG,
                    ctypes.byref(wait),
                    ctypes.sizeof(wait),
                    ctypes.byref(tag),
                    ctypes.sizeof(tag),
                    ctypes.byref(bytes_ret),
                    None,
                )

                # Empty battery bay has no active tag; move to next interface
                if not device_control or tag.value == 0:
                    continue

                bqi = _BATTERY_QUERY_INFORMATION()
                bqi.BatteryTag = tag.value
                bqi.InformationLevel = BATTERY_INFORMATION_LEVEL
                bqi.AtRate = 0

                bat_info = _BATTERY_INFORMATION()
                bat_bytes_ret = wintypes.DWORD(0)

                bat_query = _DeviceIoControl(
                    bat_handle,
                    IOCTL_BATTERY_QUERY_INFORMATION,
                    ctypes.byref(bqi),
                    ctypes.sizeof(bqi),
                    ctypes.byref(bat_info),
                    ctypes.sizeof(bat_info),
                    ctypes.byref(bat_bytes_ret),
                    None,
                )

                if not bat_query:
                    raise ctypes.WinError(ctypes.get_last_error())

                chem = (
                    bytes(bat_info.Chemistry)
                    .decode("ascii", errors="ignore")
                    .strip("\x00 ")
                )
                designed = (
                    None
                    if bat_info.DesignedCapacity in (0, BATTERY_UNKNOWN_CAPACITY)
                    else bat_info.DesignedCapacity
                )
                full_charged = (
                    None
                    if bat_info.FullChargedCapacity in (0, BATTERY_UNKNOWN_CAPACITY)
                    else bat_info.FullChargedCapacity
                )
                cycles = bat_info.CycleCount if bat_info.CycleCount > 0 else None

                health_percent = None
                if designed and full_charged:
                    health_percent = min(
                        round((full_charged / designed) * 100.0, 2), 100.0
                    )

                return _SetupApiReading(
                    designed_capacity_mwh=designed,
                    full_charged_capacity_mwh=full_charged,
                    health_pct=health_percent,
                    cycle_count=cycles,
                    chemistry=chem or None,
                )

    return _SetupApiReading()

class BatterySnapshot:
    """Unified stateful battery sampler combining PowrProf and SetupAPI metrics."""

    def __init__(self) -> None:
        self._powrprof = BatteryFromPowrprof()
        self._static_info: _SetupApiReading | None = None

    def snapshot(self) -> BatteryData:
        """Collect and return a single consistent BatteryData reading."""
        live = self._powrprof._get_data_from_powrprof()

        if not live.present:
            self._static_info = None
            return BatteryData(
                present=False,
                ac_online=live.ac_online,
            )

        # Query static hardware details once when battery is first seen (or re-inserted)
        if self._static_info is None:
            self._static_info = _read_setupapi()

        static = self._static_info
        full_cap = static.full_charged_capacity_mwh or live.full_charged_capacity_mwh

        health_pct = static.health_pct
        if health_pct is None and full_cap and static.designed_capacity_mwh:
            health_pct = min(
                round((full_cap / static.designed_capacity_mwh) * 100.0, 2),
                100.0,
            )

        return BatteryData(
            present=True,
            percent=live.percent,
            ac_online=live.ac_online,
            charging=live.charging,
            discharging=live.discharging,
            secs_left=live.secs_left,
            rate_mw=live.rate_mw,
            remaining_capacity_mwh=live.remaining_capacity_mwh,
            designed_capacity_mwh=static.designed_capacity_mwh,
            full_charged_capacity_mwh=full_cap,
            health_pct=health_pct,
            cycle_count=static.cycle_count,
            chemistry=static.chemistry,
        )

    def close(self) -> None:
        """Release any held resources (no persistent OS handles kept open)."""
        self._static_info = None

    def __enter__(self) -> "BatterySnapshot":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False


if __name__ == "__main__":
    import time

    with BatterySnapshot() as snap:
        while True:
            try:
                print(snap.snapshot())
                time.sleep(1.0)
            except KeyboardInterrupt:
                print("Closing...")
                break
