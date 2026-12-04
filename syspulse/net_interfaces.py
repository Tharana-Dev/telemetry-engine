import ctypes
import time
from ctypes import wintypes

from .net_types import (
    MIB_IF_ROW2,
    MIB_IF_TABLE2,
    NetConst,
)
from .utils import WinHandle, load_dll

_iphlpapi = load_dll("iphlpapi.dll")

_GetIfTable2 = _iphlpapi.GetIfTable2
_GetIfTable2.argtypes = [ctypes.POINTER(ctypes.POINTER(MIB_IF_TABLE2))]
_GetIfTable2.restype = wintypes.DWORD

_FreeMibTable = _iphlpapi.FreeMibTable
_FreeMibTable.argtypes = [wintypes.LPVOID]
_FreeMibTable.restype = None


class InterfaceMonitor:
    def __init__(self):
        self._prev: dict[int, tuple[float, int, int]] = {}  # {luid: (prev_time, prev_rx, prev_tx)}

    def _is_valid_interface(self, row: MIB_IF_ROW2):
        return bool(
            row.HardwareInterface
            and not row.FilterInterface
            and row.Type != NetConst.IfType.SOFTWARE_LOOPBACK
        )

    def _calculate_rates(self, luid: int, now: float, rx_bytes: int, tx_bytes: int):
        prev = self._prev.get(luid)
        self._prev[luid] = (now, rx_bytes, tx_bytes)

        if not prev:
            return 0.0, 0.0

        prev_time, prev_rx, prev_tx = prev
        dt = now - prev_time
        if dt <= 0:
            return 0.0, 0.0

        rx_delta = max(0, rx_bytes - prev_rx)
        tx_delta = max(0, tx_bytes - prev_tx)
        return (rx_delta * 8.0) / dt, (tx_delta * 8.0) / dt

    def _format_result(
        self,
        row: MIB_IF_ROW2,
        luid: int,
        download_bps: float,
        upload_bps: float,
        timestamp: float,
    ) -> dict:
        return {
            "timestamp": timestamp,
            "luid": luid,
            "type": NetConst.IfType(row.Type),
            "alias": row.Alias,
            "oper_status": int(NetConst.IfOperStatus(row.OperStatus)),
            "download_bps": download_bps,
            "upload_bps": upload_bps,
            "rx_bytes": row.InOctets,
            "tx_bytes": row.OutOctets,
            "rx_packets": row.InUcastPkts + row.InNUcastPkts,
            "tx_packets": row.OutUcastPkts + row.OutNUcastPkts,
            "rx_errors": row.InErrors,
            "tx_errors": row.OutErrors,
            "rx_drops": row.InDiscards,
            "tx_drops": row.OutDiscards,
        }

    def _prune_stale(self, seen_luids: set[int]) -> None:
        for old_luid in list(self._prev.keys()):
            if old_luid not in seen_luids:
                del self._prev[old_luid]

    def sample_all(self) -> list[dict]:
        now = time.monotonic()
        wall_ts = time.time()
        results = []
        seen_luids = set()

        table_ptr = ctypes.POINTER(MIB_IF_TABLE2)()
        res = _GetIfTable2(ctypes.byref(table_ptr))
        if res != NetConst.NO_ERROR:
            raise ctypes.WinError(res)

        with WinHandle(table_ptr, _FreeMibTable) as tbl:
            rows = ctypes.cast(tbl.contents.Table, ctypes.POINTER(MIB_IF_ROW2))

            for i in range(tbl.contents.NumEntries):
                row = rows[i]

                if not self._is_valid_interface(row):
                    continue

                luid = int(row.InterfaceLuid)
                seen_luids.add(luid)

                download_bps, upload_bps = self._calculate_rates(
                    luid, now, row.InOctets, row.OutOctets
                )

                results.append(
                    self._format_result(row, luid, download_bps, upload_bps, wall_ts)
                )

        self._prune_stale(seen_luids)
        return results