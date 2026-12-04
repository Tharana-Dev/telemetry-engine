import ctypes
import ipaddress
from ctypes import wintypes

from .net_types import NetConst
from .utils import load_dll


class _SOCKADDR_IN(ctypes.Structure):
    _fields_ = [
        ("sin_family", wintypes.WORD),
        ("sin_port", wintypes.WORD),
        ("sin_addr", ctypes.c_ubyte * 4),
        ("sin_zero", ctypes.c_char * 8)  # Fixed: 8 bytes (was 4)
    ]

class _SOCKET_ADDRESS(ctypes.Structure):
    _fields_ = [
        ("lpSockaddr", ctypes.POINTER(_SOCKADDR_IN)),
        ("iSockaddrLength", ctypes.c_int)
    ]

class _IP_ADAPTER_UNICAST_ADDRESS(ctypes.Structure):
    pass

_IP_ADAPTER_UNICAST_ADDRESS._fields_ = [
    ("Length", wintypes.ULONG),
    ("Flags", wintypes.DWORD),
    ("Next", ctypes.POINTER(_IP_ADAPTER_UNICAST_ADDRESS)),
    ("Address", _SOCKET_ADDRESS)
]

class _IP_ADAPTER_GATEWAY_ADDRESS(ctypes.Structure):
    pass

_IP_ADAPTER_GATEWAY_ADDRESS._fields_ = [
    ("Length", wintypes.ULONG),
    ("Flags", wintypes.DWORD),
    ("Next", ctypes.POINTER(_IP_ADAPTER_GATEWAY_ADDRESS)),
    ("Address", _SOCKET_ADDRESS)
]

class _IP_ADAPTER_ADDRESSES_LH(ctypes.Structure):
    pass

_IP_ADAPTER_ADDRESSES_LH._fields_ = [
    ("Length", wintypes.ULONG),                                           # ULONG Length
    ("IfIndex", wintypes.ULONG),                                          # IF_INDEX IfIndex
    ("Next", ctypes.POINTER(_IP_ADAPTER_ADDRESSES_LH)),                   # struct _IP_ADAPTER_ADDRESSES_LH *Next
    ("AdapterName", ctypes.c_char_p),                                     # PCHAR AdapterName
    ("FirstUnicastAddress", ctypes.POINTER(_IP_ADAPTER_UNICAST_ADDRESS)), # Fixed: Added ctypes.POINTER
    ("FirstAnycastAddress", ctypes.c_void_p),                             # PIP_ADAPTER_ANYCAST_ADDRESS_XP FirstAnycastAddress
    ("FirstMulticastAddress", ctypes.c_void_p),                           # PIP_ADAPTER_MULTICAST_ADDRESS_XP FirstMulticastAddress
    ("FirstDnsServerAddress", ctypes.c_void_p),                           # PIP_ADAPTER_DNS_SERVER_ADDRESS_XP FirstDnsServerAddress
    ("DnsSuffix", ctypes.c_wchar_p),                                      # PWCHAR DnsSuffix
    ("Description", ctypes.c_wchar_p),                                    # PWCHAR Description
    ("FriendlyName", ctypes.c_wchar_p),                                   # PWCHAR FriendlyName
    ("PhysicalAddress", ctypes.c_ubyte * 8),                              # BYTE PhysicalAddress[MAX_ADAPTER_ADDRESS_LENGTH]
    ("PhysicalAddressLength", wintypes.ULONG),                            # ULONG PhysicalAddressLength

    # Flags union flattened directly into bitfields
    ("DdnsEnabled", wintypes.ULONG, 1),                                   # ULONG DdnsEnabled : 1
    ("RegisterAdapterSuffix", wintypes.ULONG, 1),                         # ULONG RegisterAdapterSuffix : 1
    ("Dhcpv4Enabled", wintypes.ULONG, 1),                                 # ULONG Dhcpv4Enabled : 1
    ("ReceiveOnly", wintypes.ULONG, 1),                                   # ULONG ReceiveOnly : 1
    ("NoMulticast", wintypes.ULONG, 1),                                   # ULONG NoMulticast : 1
    ("Ipv6OtherStatefulConfig", wintypes.ULONG, 1),                       # ULONG Ipv6OtherStatefulConfig : 1
    ("NetbiosOverTcpipEnabled", wintypes.ULONG, 1),                       # ULONG NetbiosOverTcpipEnabled : 1
    ("Ipv4Enabled", wintypes.ULONG, 1),                                   # ULONG Ipv4Enabled : 1
    ("Ipv6Enabled", wintypes.ULONG, 1),                                   # ULONG Ipv6Enabled : 1
    ("Ipv6ManagedAddressConfigurationSupported", wintypes.ULONG, 1),      # ULONG Ipv6ManagedAddressConfigurationSupported : 1

    ("Mtu", wintypes.ULONG),                                              # ULONG Mtu
    ("IfType", wintypes.ULONG),                                           # IFTYPE IfType
    ("OperStatus", ctypes.c_int),                                         # IF_OPER_STATUS OperStatus
    ("Ipv6IfIndex", wintypes.ULONG),                                      # IF_INDEX Ipv6IfIndex
    ("ZoneIndices", wintypes.ULONG * 16),                                 # ULONG ZoneIndices[16]
    ("FirstPrefix", ctypes.c_void_p),                                     # PIP_ADAPTER_PREFIX_XP FirstPrefix
    ("TransmitLinkSpeed", ctypes.c_ulonglong),                            # ULONG64 TransmitLinkSpeed
    ("ReceiveLinkSpeed", ctypes.c_ulonglong),                             # ULONG64 ReceiveLinkSpeed
    ("FirstWinsServerAddress", ctypes.c_void_p),                          # PIP_ADAPTER_WINS_SERVER_ADDRESS_LH FirstWinsServerAddress
    ("FirstGatewayAddress", ctypes.POINTER(_IP_ADAPTER_GATEWAY_ADDRESS)), # Fixed: Added ctypes.POINTER
    ("Ipv4Metric", wintypes.ULONG),                                       # ULONG Ipv4Metric
    ("Ipv6Metric", wintypes.ULONG),                                       # ULONG Ipv6Metric
    ("Luid", ctypes.c_ulonglong),                                         # IF_LUID Luid
]

_iphlpapi = load_dll("iphlpapi.dll")
_GetAdaptersAddresses = _iphlpapi.GetAdaptersAddresses
_GetAdaptersAddresses.argtypes = [
    wintypes.ULONG,      #Family
    wintypes.ULONG,      #Flags
    wintypes.LPVOID,     #Reserved
    wintypes.LPVOID,     #AdapterAddresses
    wintypes.PULONG
]
_GetAdaptersAddresses.restype = wintypes.ULONG

_SendARP = _iphlpapi.SendARP
_SendARP.argtypes = [
    wintypes.DWORD,  #(DestIP) → The Router's IP 
    wintypes.DWORD,  #(SrcIP) → Your Device's IP 
    wintypes.LPVOID,  #(pMacAddr) → Address of an 8-byte buffer
    ctypes.POINTER(wintypes.ULONG) #(PhyAddrLen) → ctypes.byref(mac_len) where mac_len = wintypes.ULONG(8)
]
_SendARP.restype = wintypes.DWORD

def _extract_ipv4(first_ptr) -> str | None:
    while first_ptr:
        sa_ptr = first_ptr.contents.Address.lpSockaddr
        if sa_ptr and sa_ptr.contents.sin_family == NetConst.AF_INET:
            return str(ipaddress.IPv4Address(bytes(sa_ptr.contents.sin_addr)))
        first_ptr = first_ptr.contents.Next
    return None 

def _ip_to_le_dword(ip_str: str) -> int:
    """Convert an IPv4 string to a little-endian 32-bit DWORD using ipaddress."""
    packed_ip = ipaddress.IPv4Address(ip_str).packed
    return int.from_bytes(packed_ip, byteorder="little")


def _get_mac_via_arp(dest_ip: str, src_ip: str | None = None) -> str | None:
    """Resolve an IPv4 address to its MAC address on the local network via Windows SendARP."""
    try:
        dest_dword = _ip_to_le_dword(dest_ip)
        src_dword = _ip_to_le_dword(src_ip) if src_ip is not None else 0
    except ipaddress.AddressValueError:
        return None

    mac_buf = (ctypes.c_ubyte * 8)()
    mac_len = wintypes.ULONG(8)

    status = _SendARP(
        wintypes.DWORD(dest_dword),
        wintypes.DWORD(src_dword),
        mac_buf,
        ctypes.byref(mac_len),
    )

    if status != NetConst.NO_ERROR:
        return None

    return bytes(mac_buf[: mac_len.value]).hex(":").upper() #Built-in Python stdlib 

def get_adapter_addresses() -> dict[int, tuple[str | None, str | None, str | None]]:
    flags = getattr(NetConst, "GAA_FLAG_INCLUDE_GATEWAYS", 0x0080)
    family = getattr(NetConst, "AF_INET", 2)

    buf_len = wintypes.ULONG(15000)  # Recommended initial buffer size by MSDN
    buf = None

    for _ in range(3):
        buf = ctypes.create_string_buffer(buf_len.value)
        status = _GetAdaptersAddresses(
            wintypes.ULONG(family),
            wintypes.ULONG(flags),
            None,
            buf,
            ctypes.byref(buf_len),
        )
        if status == NetConst.NO_ERROR:
            break
        if status != getattr(NetConst, "ERROR_BUFFER_OVERFLOW", 111):
            return {}
    else:
        return {}

    results: dict[int, tuple[str | None, str | None, str | None]] = {}
    curr_ptr = ctypes.cast(buf, ctypes.POINTER(_IP_ADAPTER_ADDRESSES_LH))


    while curr_ptr:
        adapter = curr_ptr.contents
        luid = int(adapter.Luid)
        device_ip = _extract_ipv4(adapter.FirstUnicastAddress)
        router_ip = _extract_ipv4(adapter.FirstGatewayAddress)
        router_mac = _get_mac_via_arp(router_ip, device_ip) if router_ip else None

        mac_len = adapter.PhysicalAddressLength
        device_mac = (
            bytes(adapter.PhysicalAddress[:mac_len]).hex(":").upper()
            if mac_len > 0
            else None
        )

        results[luid] = (device_ip, device_mac, router_ip, router_mac)
        curr_ptr = adapter.Next

    return results

if __name__ == "__main__":
    addresses = get_adapter_addresses()
    if not addresses:
        print("No adapter addresses found.")
    else:
        for luid, (device_ip, router_ip, router_mac) in addresses.items():
            print(
                f"LUID: {luid:<18} | "
                f"Device IP: {device_ip!s:<15} | "
                f"Router IP: {router_ip!s:<15} | "
                f"Router MAC: {router_mac}"
            )
