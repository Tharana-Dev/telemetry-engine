from engine.models import NetworkSnapshot
from syspulse.net_types import NetConst
from syspulse.network import NetworkMonitor


class UniversalNetworkSampler:
    def __init__(self) -> None:
        self._monitor = NetworkMonitor()
        self._primed = False

    def get_network_snapshot(self) -> list[NetworkSnapshot] | None:
        try:
            raw_snapshots = self._monitor.snapshot()
        except Exception:
            return None

        if not raw_snapshots:
            return None

        if not self._primed:
            self._primed = True
            return []

        return [
            NetworkSnapshot(
                interface=snap.interface,
                status="CONNECTED" if snap.status == NetConst.IfOperStatus.UP else "DISCONNECTED",
                timestamp=snap.timestamp,
                download_bps=snap.download_bps,
                upload_bps=snap.upload_bps,
                rx_bytes=snap.rx_bytes,
                tx_bytes=snap.tx_bytes,
                rx_packets=snap.rx_packets,
                tx_packets=snap.tx_packets,
                latency_ms=snap.latency_ms,
                jitter_ms=snap.jitter_ms,
                packet_loss_pct=snap.packet_loss_pct,
                rx_errors=snap.rx_errors,
                tx_errors=snap.tx_errors,
                rx_drops=snap.rx_drops,
                tx_drops=snap.tx_drops,
                device_ip=snap.device_ip,
                device_mac=snap.device_mac,
                router_ip=snap.router_ip,
                router_mac=snap.router_mac,
                ssid=snap.ssid,
                signal_strength=snap.signal_strength,
                location_denied=snap.location_denied,
            )
            for snap in raw_snapshots
        ]

    def close(self) -> None:
        self._monitor.close()
