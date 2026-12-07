import ctypes
import getpass
import platform
import socket
from ctypes import wintypes
from dataclasses import dataclass
from enum import Enum, auto

from syspulse import memory
from syspulse.battery import BatterySnapshot
from syspulse.hardware import build_hardware_info
from syspulse.net_interfaces import InterfaceMonitor


class DeviceType(Enum):
    LAPTOP = auto()
    DESKTOP = auto()
    UNKNOWN = auto()

    @property
    def label(self) -> str:
        labels = {
            DeviceType.LAPTOP: "Laptop Workstation",
            DeviceType.DESKTOP: "Desktop Workstation",
            DeviceType.UNKNOWN: "Unknown System",
        }
        return labels[self]


@dataclass(frozen=True)
class SystemProfile:
    # Identity & OS
    device_type: DeviceType
    os_name: str
    os_release: str
    hostname: str
    username: str

    # Hardware Baseline
    cpu_summary: str
    ram_total_gb: int
    uptime_hours: float

    # Power Context
    has_battery: bool
    power_source: str
    battery_percent: int | None

    # Pre-Flight Readiness
    net_sensors_ok: bool
    net_interface: str


class GetData:
    def collect(self) -> SystemProfile:
        """Collects all Windows system telemetry and returns an immutable SystemProfile."""
        device_type, has_battery, power_source, battery_percent = (
            self._detect_device_and_power()
        )
        net_ok, nic_name = self._check_network_status()

        return SystemProfile(
            device_type=device_type,
            os_name="Windows",
            os_release=platform.release(),
            hostname=socket.gethostname(),
            username=self._get_username(),
            cpu_summary=self._get_cpu_summary(),
            ram_total_gb=self._get_ram_total_gb(),
            uptime_hours=self._get_uptime_hours(),
            has_battery=has_battery,
            power_source=power_source,
            battery_percent=battery_percent,
            net_sensors_ok=net_ok,
            net_interface=nic_name,
        )

    def _get_cpu_summary(self) -> str:
        try:
            hw = build_hardware_info()
            if hw.cpu_name:
                return hw.cpu_name
        except Exception:
            pass
        return platform.processor() or "Unknown CPU"

    def _get_ram_total_gb(self) -> int:
        try:
            return round(memory.virtual_memory().total / (1024**3))
        except Exception:
            return 0

    def _get_uptime_hours(self) -> float:
        try:
            kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
            kernel32.GetTickCount64.restype = ctypes.c_uint64
            ms = kernel32.GetTickCount64()
            return round(ms / (1000 * 3600), 1)
        except Exception:
            return 0.0

    def _get_username(self) -> str:
        """Fetches the Windows Display Name natively via netapi32 (no subprocess)."""
        try:
            class USER_INFO_10(ctypes.Structure):
                _fields_ = [
                    ("usri10_name", wintypes.LPWSTR),
                    ("usri10_comment", wintypes.LPWSTR),
                    ("usri10_usr_comment", wintypes.LPWSTR),
                    ("usri10_full_name", wintypes.LPWSTR),
                ]

            raw_user = getpass.getuser()
            bufptr = ctypes.c_void_p()
            netapi32 = ctypes.WinDLL("netapi32.dll", use_last_error=True)

            res = netapi32.NetUserGetInfo(None, raw_user, 10, ctypes.byref(bufptr))
            if res == 0:
                info = ctypes.cast(bufptr, ctypes.POINTER(USER_INFO_10)).contents
                full_name = info.usri10_full_name
                netapi32.NetApiBufferFree(bufptr)
                if full_name and full_name.strip():
                    return full_name.strip()
        except Exception:
            pass

        name = getpass.getuser() or "User"
        if "\\" in name:
            name = name.rsplit("\\", 1)[-1]
        name = name.strip() or "User"
        return name[:1].upper() + name[1:]

    def _detect_device_and_power(
        self,
    ) -> tuple[DeviceType, bool, str, int | None]:
        try:
            with BatterySnapshot() as batt:
                data = batt.snapshot()

            if not data.present:
                return (DeviceType.DESKTOP, False, "Mains AC", None)

            power_source = "AC Power" if data.online else "Battery"
            percent = round(data.capacity) if data.capacity is not None else None
            return (DeviceType.LAPTOP, True, power_source, percent)
        except Exception:
            return (DeviceType.UNKNOWN, False, "Unknown", None)

    def _check_network_status(self) -> tuple[bool, str]:
        try:
            with InterfaceMonitor() as im:
                for iface in im.snapshot():
                    if iface.get("oper_status") == "UP":
                        return True, iface.get("name") or "Connected"
        except Exception:
            pass

        return False, "Offline"
