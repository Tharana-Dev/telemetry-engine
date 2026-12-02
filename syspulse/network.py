import threading
import time
from dataclasses import dataclass
from datetime import datetime

from .net_interfaces import InterfaceMonitor
from .net_ping import PingMonitor
from .net_types import NetConst


@dataclass(frozen=True, slots=True)
class NetworkSnapshot:
    # 1. Core Metadata
    interface: str
    status: NetConst.IfOperStatus = NetConst.IfOperStatus.UNKNOWN
    timestamp: float = 0.0

    # 2. Throughput Rates (bits per second)
    download_bps: float = 0.0
    upload_bps: float = 0.0

    # 3. Cumulative Counters (bytes/packets)
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_packets: int = 0
    tx_packets: int = 0

    # 4. Connection Quality (None = timeout/unreachable)
    latency_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float | None = None

    # 5. Interface Health
    rx_errors: int = 0
    tx_errors: int = 0
    rx_drops: int = 0
    tx_drops: int = 0

class NetworkMonitor:
    def __init__(self, target_ip=NetConst.DEFAULT_PING_HOST, ping_interval=1.0):
        self._target_ip = target_ip
        self._ping_interval = ping_interval
        self._interfaces = InterfaceMonitor()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._latest_quality = (None, None, None)
        self._has_up_interface = True

        self._ping_thread = threading.Thread(target=self._ping_loop, daemon=True)
        self._ping_thread.start()

    def _ping_loop(self):
        with PingMonitor() as pinger:
            while not self._stop_event.is_set():
                if self._has_up_interface:
                    quality = pinger.sample(self._target_ip)
                else:
                    quality = (None, None, None)

                with self._lock:
                    self._latest_quality = quality

                self._stop_event.wait(self._ping_interval)

    def snapshot(self) -> list[NetworkSnapshot]:
        rows = self._interfaces.sample_all()
        self._has_up_interface = any(
            r["oper_status"] == NetConst.IfOperStatus.UP for r in rows
        )

        with self._lock:
            lat, jit, loss = self._latest_quality

        result: list[NetworkSnapshot] = []
        for r in rows:
            status = NetConst.IfOperStatus(r["oper_status"])
            is_up = status == NetConst.IfOperStatus.UP
            q_lat, q_jit, q_loss = (lat, jit, loss) if is_up else (None, None, None)

            result.append(
                NetworkSnapshot(
                    interface=r["alias"],
                    status=status,
                    timestamp=r["timestamp"],
                    download_bps=r["download_bps"],
                    upload_bps=r["upload_bps"],
                    rx_bytes=r["rx_bytes"],
                    tx_bytes=r["tx_bytes"],
                    rx_packets=r["rx_packets"],
                    tx_packets=r["tx_packets"],
                    latency_ms=q_lat,
                    jitter_ms=q_jit,
                    packet_loss_pct=q_loss,
                    rx_errors=r["rx_errors"],
                    tx_errors=r["tx_errors"],
                    rx_drops=r["rx_drops"],
                    tx_drops=r["tx_drops"],
                )
            )
        return result


    def close(self) -> None:
        self._stop_event.set()
        self._ping_thread.join(timeout=2.0)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


if __name__ == "__main__":
    with NetworkMonitor() as net:
        for tick in range(1, 11):
            print(f"\n=== Tick {tick} ===")
            for snap in net.snapshot():
                ts = datetime.fromtimestamp(snap.timestamp).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                lat = f"{snap.latency_ms:.1f} ms" if snap.latency_ms is not None else "N/A"
                jit = f"{snap.jitter_ms:.1f} ms" if snap.jitter_ms is not None else "N/A"
                loss = f"{snap.packet_loss_pct:.1f}%" if snap.packet_loss_pct is not None else "N/A"

                print(
                    f"[{snap.interface}] ({snap.status.name}) @ {ts}\n"
                    f"  Rates    : ↓ {snap.download_bps / 1_000_000:6.2f} Mbps | ↑ {snap.upload_bps / 1_000_000:6.2f} Mbps\n"
                    f"  Counters : RX {snap.rx_bytes:,} B ({snap.rx_packets:,} pkts) | TX {snap.tx_bytes:,} B ({snap.tx_packets:,} pkts)\n"
                    f"  Quality  : Latency={lat} | Jitter={jit} | Loss={loss}\n"
                    f"  Health   : Errors (RX/TX)={snap.rx_errors}/{snap.tx_errors} | Drops (RX/TX)={snap.rx_drops}/{snap.tx_drops}"
                )
            time.sleep(1.0)
