import ctypes
from ctypes import wintypes
from enum import IntEnum

from .utils import INVALID_HANDLE_VALUE


class NetConst:
    # General / Standalone constants
    NO_ERROR = 0
    INVALID_HANDLE_VALUE = INVALID_HANDLE_VALUE

    # MIB_IF_ROW2 array sizes
    IF_MAX_STRING_SIZE = 256
    IF_MAX_STR_LEN = IF_MAX_STRING_SIZE + 1  # 257 (includes null terminator)
    IF_MAX_PHYS_ADDRESS_LENGTH = 32

    # Ping defaults & buffer sizing
    PING_TIMEOUT_MS = 1000                   # Max wait per ping (ms)
    DEFAULT_PING_HOST = "1.1.1.1"
    DEFAULT_PING_INTERVAL = 1.0
    DEFAULT_PING_PAYLOAD = b"syspulse_ping"
    ICMP_ERROR_PADDING = 8                   # Extra bytes reserved by IcmpSendEcho

    # IP and Mac address constants
    AF_INET = 2                         # IPv4 addresses only
    GAA_FLAG_INCLUDE_GATEWAYS = 0x0080  # Include Default Gateway (Router IP)
    INITIAL_ADAPTER_BUF_SIZE = 15000   # 15 KB starting buffer
    ERROR_SUCCESS = 0
    ERROR_BUFFER_OVERFLOW = 111
    ERROR_NO_DATA = 232

    ERROR_ACCESS_DENIED = 5             # Windows 11 Location Services is OFF

    # WLAN / SSID constants
    WLAN_API_VERSION_2_0 = 2
    WLAN_STATE_NOT_READY = 0
    WLAN_STATE_CONNECTED = 1
    WLAN_STATE_DISCONNECTED = 4
    WLAN_INTF_OPCODE_CURRENT_CONNECTION = 7
    WLAN_MAX_NAME_LENGTH = 256
    DOT11_SSID_MAX_LENGTH = 32

    class IfType(IntEnum):
        OTHER = -1
        ETHERNET_CSMACD = 6                  # Wired Ethernet
        PPP = 23                             # Point-to-Point / Dial-up
        SOFTWARE_LOOPBACK = 24               # Loopback (127.0.0.1)
        IEEE80211 = 71                       # Wi-Fi
        TUNNEL = 131                         # VPN / Tunnel

        @classmethod
        def _missing_(cls, value):
            return cls.OTHER

    class IpStatus(IntEnum):
        UNKNOWN = -1
        SUCCESS = 0                          # Ping succeeded cleanly
        DEST_NET_UNREACH = 11002             # Destination network unreachable
        DEST_HOST_UNREACH = 11003            # Router reported destination unreachable
        REQ_TIMED_OUT = 11010                # Timed out (packet lost)
        TTL_EXPIRED = 11013                  # TTL expired in transit

        @classmethod
        def _missing_(cls, value):
            return cls.UNKNOWN

    class IfOperStatus(IntEnum):
        UP = 1
        DOWN = 2
        TESTING = 3
        UNKNOWN = 4
        DORMANT = 5
        NOT_PRESENT = 6
        LOWER_LAYER_DOWN = 7

        @classmethod
        def _missing_(cls, value):
            return cls.UNKNOWN

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.ULONG),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8)
    ]

class MIB_IF_ROW2(ctypes.Structure):
    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64),
        ("InterfaceIndex", ctypes.c_uint32),
        ("InterfaceGuid", GUID),
        ("Alias", wintypes.WCHAR *NetConst.IF_MAX_STR_LEN),
        ("Description", wintypes.WCHAR *NetConst.IF_MAX_STR_LEN),
        ("PhysicalAddressLength", wintypes.ULONG),
        ("PhysicalAddress", ctypes.c_ubyte * NetConst.IF_MAX_PHYS_ADDRESS_LENGTH),
        ("PermanentPhysicalAddress", ctypes.c_ubyte * NetConst.IF_MAX_PHYS_ADDRESS_LENGTH),
        ("Mtu", wintypes.ULONG),
        ("Type", wintypes.ULONG),
        ("TunnelType", ctypes.c_int),
        ("MediaType", ctypes.c_int),
        ("PhysicalMediumType", ctypes.c_int),
        ("AccessType", ctypes.c_int),
        ("DirectionType", ctypes.c_int),
        ("HardwareInterface", ctypes.c_ubyte, 1),
        ("FilterInterface", ctypes.c_ubyte, 1),
        ("ConnectorPresent", ctypes.c_ubyte, 1),
        ("NotAuthenticated", ctypes.c_ubyte, 1),
        ("NotMediaConnected", ctypes.c_ubyte, 1),
        ("Paused", ctypes.c_ubyte, 1),
        ("LowPower", ctypes.c_ubyte, 1),
        ("EndPointInterface", ctypes.c_ubyte, 1),
        ("OperStatus", ctypes.c_int),
        ("AdminStatus", ctypes.c_int),
        ("MediaConnectState",ctypes.c_int),
        ("NetworkGuid", GUID),
        ("ConnectionType", ctypes.c_int),
        ("TransmitLinkSpeed", ctypes.c_ulonglong),
        ("ReceiveLinkSpeed", ctypes.c_ulonglong),
        ("InOctets", ctypes.c_ulonglong),
        ("InUcastPkts", ctypes.c_ulonglong),
        ("InNUcastPkts", ctypes.c_ulonglong),
        ("InDiscards", ctypes.c_ulonglong),
        ("InErrors", ctypes.c_ulonglong),
        ("InUnknownProtos", ctypes.c_ulonglong),
        ("InUcastOctets", ctypes.c_ulonglong),
        ("InMulticastOctets", ctypes.c_ulonglong),
        ("InBroadcastOctets", ctypes.c_ulonglong),
        ("OutOctets", ctypes.c_ulonglong),
        ("OutUcastPkts", ctypes.c_ulonglong),
        ("OutNUcastPkts", ctypes.c_ulonglong),
        ("OutDiscards", ctypes.c_ulonglong),
        ("OutErrors", ctypes.c_ulonglong),
        ("OutUcastOctets", ctypes.c_ulonglong),
        ("OutMulticastOctets", ctypes.c_ulonglong),
        ("OutBroadcastOctets", ctypes.c_ulonglong),
        ("OutQLen", ctypes.c_ulonglong),
    ]

class MIB_IF_TABLE2(ctypes.Structure):
    _fields_ = [
        ("NumEntries", wintypes.ULONG),
        ("Table", MIB_IF_ROW2 * 1)
    ]

class IP_OPTION_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Ttl", ctypes.c_ubyte),
        ("Tos",  ctypes.c_ubyte),
        ("Flags", ctypes.c_ubyte),
        ("OptionsSize", ctypes.c_ubyte),
        ("OptionsData", ctypes.POINTER(ctypes.c_ubyte))
    ]

class ICMP_ECHO_REPLY(ctypes.Structure):
    _fields_ = [
        ("Address",wintypes.ULONG),
        ("Status", wintypes.ULONG),
        ("RoundTripTime", wintypes.ULONG),
        ("DataSize", wintypes.WORD),
        ("Reserved", wintypes.WORD),
        ("Data", wintypes.LPVOID),
        ("Options", IP_OPTION_INFORMATION)
    ]

class WLAN_INTERFACE_INFO(ctypes.Structure):
    _fields_ = [
        ("InterfaceGuid", GUID),
        ("strInterfaceDescription", wintypes.WCHAR * NetConst.WLAN_MAX_NAME_LENGTH),
        ("isState", wintypes.DWORD),
    ]


class WLAN_INTERFACE_INFO_LIST(ctypes.Structure):
    _fields_ = [
        ("dwNumberOfItems", wintypes.DWORD),
        ("dwIndex", wintypes.DWORD),
        ("InterfaceInfo", WLAN_INTERFACE_INFO * 1),
    ]


class DOT11_SSID(ctypes.Structure):
    _fields_ = [
        ("uSSIDLength", wintypes.ULONG),
        ("ucSSID", ctypes.c_ubyte * NetConst.DOT11_SSID_MAX_LENGTH),
    ]


class WLAN_ASSOCIATION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("dot11Ssid", DOT11_SSID),
        ("dot11BssType", ctypes.c_int),
        ("dot11Bssid", ctypes.c_ubyte * 6),
        ("dot11PhyType", ctypes.c_int),
        ("uDot11PhyIndex", wintypes.ULONG),
        ("wlanSignalQuality", wintypes.ULONG),
        ("ulRxRate", wintypes.ULONG),
        ("ulTxRate", wintypes.ULONG),
    ]


class WLAN_SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("bSecurityEnabled", wintypes.BOOL),
        ("bOneXEnabled", wintypes.BOOL),
        ("dot11AuthAlgorithm", ctypes.c_int),
        ("dot11CipherAlgorithm", ctypes.c_int),
    ]


class WLAN_CONNECTION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("isState", ctypes.c_int),
        ("wlanConnectionMode", ctypes.c_int),
        ("strProfileName", wintypes.WCHAR * NetConst.WLAN_MAX_NAME_LENGTH),
        ("wlanAssociationAttributes", WLAN_ASSOCIATION_ATTRIBUTES),
        ("wlanSecurityAttributes", WLAN_SECURITY_ATTRIBUTES),
    ]

if __name__ == "__main__":
    print(f"Size of _MIB_IF_ROW2: {ctypes.sizeof(MIB_IF_ROW2)}") 