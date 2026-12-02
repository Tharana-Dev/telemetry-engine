import ctypes
import ipaddress
from collections import defaultdict, deque
from ctypes import wintypes
from itertools import pairwise

from .net_types import ICMP_ECHO_REPLY, IP_OPTION_INFORMATION, NetConst
from .utils import WinHandle, load_dll


def _ip_to_dword(ip_str: str):
    ip_bytes = ipaddress.IPv4Address(ip_str).packed
    return int.from_bytes(ip_bytes, 'little')

def dword_to_ip(addr: int) -> str:
    return str(ipaddress.IPv4Address(addr.to_bytes(4, "little")))

_iphlpapi =load_dll("iphlpapi.dll")

_IcmpCreateFile = _iphlpapi.IcmpCreateFile
_IcmpCreateFile.argtypes = []
_IcmpCreateFile.restype = wintypes.HANDLE

_IcmpCloseHandle = _iphlpapi.IcmpCloseHandle
_IcmpCloseHandle.argtypes = [wintypes.HANDLE]
_IcmpCloseHandle.restype = wintypes.BOOL

_IcmpSendEcho = _iphlpapi.IcmpSendEcho
_IcmpSendEcho.argtypes = [
    wintypes.HANDLE,                      # IcmpHandle
    wintypes.DWORD,                       # DestinationAddress
    wintypes.LPVOID,                      # RequestData
    wintypes.WORD,                        # RequestSize
    ctypes.POINTER(IP_OPTION_INFORMATION),# RequestOptions
    wintypes.LPVOID,                      # ReplyBuffer
    wintypes.DWORD,                       # ReplySize
    wintypes.DWORD                        # Timeout
]
_IcmpSendEcho.restype = wintypes.DWORD


class PingMonitor:
    def __init__(self, history_size: int = 20):
        h_icmp = _IcmpCreateFile()
        if not h_icmp or h_icmp == NetConst.INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())

        self._handle: WinHandle | None = WinHandle(h_icmp, _IcmpCloseHandle)
        # Automatically creates a fresh deque(maxlen=history_size) for each new IP
        self._history: dict[str, deque[float | None]] = defaultdict(
            lambda: deque(maxlen=history_size)
        )
        self.reply_size = (
            ctypes.sizeof(ICMP_ECHO_REPLY)
            + len(NetConst.DEFAULT_PING_PAYLOAD)
            + NetConst.ICMP_ERROR_PADDING
        )
        self.reply_buffer = ctypes.create_string_buffer(self.reply_size)

    def close(self):
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def __enter__(self):
        if self._handle is None:
            raise RuntimeError("Cannot enter a closed PingMonitor.")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def sample(
        self, ip_addr: str = NetConst.DEFAULT_PING_HOST
    ) -> tuple[float | None, float | None, float]:
        if self._handle is None or self._handle.handle is None:
            raise RuntimeError("PingMonitor is closed.")

        dword_ip = _ip_to_dword(ip_addr)

        num_replies = _IcmpSendEcho(
            self._handle.handle,
            dword_ip,
            NetConst.DEFAULT_PING_PAYLOAD,
            len(NetConst.DEFAULT_PING_PAYLOAD),
            None,
            self.reply_buffer,
            self.reply_size,
            NetConst.PING_TIMEOUT_MS,
        )

        reply = ctypes.cast(self.reply_buffer, ctypes.POINTER(ICMP_ECHO_REPLY))

        if num_replies >= 1 and reply.contents.Status == NetConst.IpStatus.SUCCESS:
            round_trip_time: float | None = float(reply.contents.RoundTripTime)
        else:
            round_trip_time = None

        # Look up (or auto-create) the rolling window specific to this target IP
        history = self._history[ip_addr]
        history.append(round_trip_time)

        packet_loss_pct = (history.count(None) / len(history)) * 100.0

        valid = [x for x in history if x is not None]
        if len(valid) >= 2:
            jitter_ms: float | None = sum(
                abs(b - a) for a, b in pairwise(valid)
            ) / (len(valid) - 1)
        else:
            jitter_ms = None

        return (round_trip_time, jitter_ms, packet_loss_pct)
