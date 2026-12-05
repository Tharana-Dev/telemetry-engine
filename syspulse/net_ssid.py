import ctypes
from ctypes import wintypes

from .net_types import (
    GUID,
    WLAN_CONNECTION_ATTRIBUTES,
    WLAN_INTERFACE_INFO,
    WLAN_INTERFACE_INFO_LIST,
    NetConst,
)
from .utils import WinHandle, load_dll

_wlanapi = load_dll("wlanapi.dll")

_WlanOpenHandle = _wlanapi.WlanOpenHandle
_WlanOpenHandle.argtypes = [
    wintypes.DWORD,
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.HANDLE),
]
_WlanOpenHandle.restype = wintypes.DWORD

_WlanCloseHandle = _wlanapi.WlanCloseHandle
_WlanCloseHandle.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_WlanCloseHandle.restype = wintypes.DWORD

_WlanEnumInterfaces = _wlanapi.WlanEnumInterfaces
_WlanEnumInterfaces.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(WLAN_INTERFACE_INFO_LIST)),
]
_WlanEnumInterfaces.restype = wintypes.DWORD

_WlanQueryInterface = _wlanapi.WlanQueryInterface
_WlanQueryInterface.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(GUID),
    ctypes.c_int,
    wintypes.LPVOID,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_int),
]
_WlanQueryInterface.restype = wintypes.DWORD

_WlanFreeMemory = _wlanapi.WlanFreeMemory
_WlanFreeMemory.argtypes = [ctypes.c_void_p]
_WlanFreeMemory.restype = None


def get_wifi_ssid() -> tuple[str | None, int | None, bool]:
    """Return (ssid, signal_strength, location_denied)."""
    neg_ver = wintypes.DWORD(0)
    h_wlan = wintypes.HANDLE()

    status = _WlanOpenHandle(
        NetConst.WLAN_API_VERSION_2_0,
        None,
        ctypes.byref(neg_ver),
        ctypes.byref(h_wlan),
    )
    if status != NetConst.ERROR_SUCCESS:
        return None, None, False

    with WinHandle(h_wlan, lambda h: _WlanCloseHandle(h, None)) as client:
        list_ptr = ctypes.POINTER(WLAN_INTERFACE_INFO_LIST)()

        status = _WlanEnumInterfaces(client, None, ctypes.byref(list_ptr))
        if status != NetConst.ERROR_SUCCESS:
            return None, None, False

        with WinHandle(list_ptr, _WlanFreeMemory) as lst:
            cards = ctypes.cast(
                lst.contents.InterfaceInfo, ctypes.POINTER(WLAN_INTERFACE_INFO)
            )

            for i in range(lst.contents.dwNumberOfItems):
                iface = cards[i]
                if iface.isState != NetConst.WLAN_STATE_CONNECTED:
                    continue

                data_size = wintypes.DWORD(0)
                conn_ptr = ctypes.c_void_p()

                status = _WlanQueryInterface(
                    client,
                    ctypes.byref(iface.InterfaceGuid),
                    NetConst.WLAN_INTF_OPCODE_CURRENT_CONNECTION,
                    None,
                    ctypes.byref(data_size),
                    ctypes.byref(conn_ptr),
                    None,
                )

                if status == NetConst.ERROR_ACCESS_DENIED:
                    return None, None, True
                if status != NetConst.ERROR_SUCCESS:
                    return None, None, False

                with WinHandle(conn_ptr, _WlanFreeMemory) as raw_ptr:
                    conn = ctypes.cast(
                        raw_ptr, ctypes.POINTER(WLAN_CONNECTION_ATTRIBUTES)
                    )
                    assoc = conn.contents.wlanAssociationAttributes
                    signal_strength = assoc.wlanSignalQuality
                    ssid = bytes(
                        assoc.dot11Ssid.ucSSID[: assoc.dot11Ssid.uSSIDLength]
                    ).decode("utf-8", errors="replace")
                    return ssid, signal_strength, False

    return None, None, False


if __name__ == "__main__":
    ssid, signal_strength, location_denied = get_wifi_ssid()
    print(f"Connected SSID: {ssid} | Signal Strength: {signal_strength} | Location Denied: {location_denied}")