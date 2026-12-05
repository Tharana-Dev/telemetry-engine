import threading
import time
from dataclasses import dataclass
from datetime import datetime

from .net_address import get_adapter_addresses
from .net_interfaces import InterfaceMonitor
from .net_ping import PingMonitor
from .net_ssid import get_wifi_ssid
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

    # 6. IP Addresses and Mac Addresses (None = not available)
    device_ip: str | None = None
    device_mac: str | None = None
    router_ip: str | None = None
    router_mac: str | None = None

    # 7. Wi-Fi SSID (None = not connected / not Wi-Fi / not available)
    ssid: str | None = None
    signal_strength: int | None = None
    location_denied: bool = False


class NetworkMonitor:
    def __init__(
        self,
        target_ip=NetConst.DEFAULT_PING_HOST,
        ping_interval: float = 1.0,
        address_interval: float = 1800.0,  # 30 minutes
    ):
        self._target_ip = target_ip
        self._ping_interval = ping_interval
        self._address_interval = address_interval
        self._interfaces = InterfaceMonitor()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._address_refresh_event = threading.Event()

        self._latest_quality = (None, None, None)
        self._latest_addresses: dict[
            int, tuple[str | None, str | None, str | None, str | None]
        ] = {}
        self._latest_ssid: str | None = None
        self._location_denied: bool = False
        self._latest_signal_strength: int | None = None
        self._last_oper_states: dict[int, int] = {}
        self._has_up_interface = True

        self._ping_thread = threading.Thread(target=self._ping_loop, daemon=True)
        self._address_thread = threading.Thread(target=self._address_loop, daemon=True)
        self._ping_thread.start()
        self._address_thread.start()

    def _ping_loop(self) -> None:
        with PingMonitor() as pinger:
            while not self._stop_event.is_set():
                if self._has_up_interface:
                    quality = pinger.sample(self._target_ip)
                else:
                    quality = (None, None, None)

                with self._lock:
                    self._latest_quality = quality

                self._stop_event.wait(self._ping_interval)

    def _address_loop(self) -> None:
        while not self._stop_event.is_set():
            self._address_refresh_event.clear()
            addresses = get_adapter_addresses()
            ssid, signal_strength, location_denied = (
                get_wifi_ssid() if self._has_up_interface else (None, None, False)
            )

            with self._lock:
                self._latest_addresses = addresses
                self._latest_ssid = ssid
                self._location_denied = location_denied
                self._latest_signal_strength = signal_strength

            self._address_refresh_event.wait(self._address_interval)

    def snapshot(self) -> list[NetworkSnapshot]:
        rows = self._interfaces.sample_all()

        current_states = {r["luid"]: r["oper_status"] for r in rows}
        self._has_up_interface = any(
            status == NetConst.IfOperStatus.UP for status in current_states.values()
        )
        if current_states != self._last_oper_states:
            self._last_oper_states = current_states
            self._address_refresh_event.set()

        with self._lock:
            lat, jit, loss = self._latest_quality
            addresses = self._latest_addresses
            ssid = self._latest_ssid
            signal_strength = self._latest_signal_strength
            location_denied = self._location_denied

        result: list[NetworkSnapshot] = []
        for r in rows:
            status = NetConst.IfOperStatus(r["oper_status"])
            is_up = status == NetConst.IfOperStatus.UP
            is_wifi = r["type"] == NetConst.IfType.IEEE80211
            q_lat, q_jit, q_loss = (lat, jit, loss) if is_up else (None, None, None)

            device_ip, device_mac, router_ip, router_mac = addresses.get(
                r["luid"], (None, None, None, None)
            )
            if not is_up or (device_ip and device_ip.startswith("169.254.")):
                device_ip = None
                router_ip = None
                router_mac = None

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
                    device_ip=device_ip,
                    device_mac=device_mac,
                    router_ip=router_ip,
                    router_mac=router_mac,
                    ssid=ssid if (is_up and is_wifi) else None,
                    signal_strength=signal_strength if (is_up and is_wifi) else None,               
                    location_denied=location_denied if (is_up and is_wifi) else False,
                )
            )
        return result

    def close(self) -> None:
        self._stop_event.set()
        self._address_refresh_event.set()
        self._ping_thread.join(timeout=2.0)
        self._address_thread.join(timeout=2.0)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.close()
        return False


if __name__ == "__main__":
    with NetworkMonitor() as net:
        for tick in range(1, 11):
            print(f"\n=== Tick {tick} ===")
            for snap in net.snapshot():
                ts = datetime.fromtimestamp(snap.timestamp).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                lat = f"{snap.latency_ms:.1f} ms" if snap.latency_ms is not None else "N/A"
                jit = f"{snap.jitter_ms:.1f} ms" if snap.jitter_ms is not None else "N/A"
                loss = f"{snap.packet_loss_pct:.1f}%" if snap.packet_loss_pct is not None else "N/A"

                dev_ip = snap.device_ip or "N/A"
                dev_mac = snap.device_mac or "N/A"
                rtr_ip = snap.router_ip or "N/A"
                rtr_mac = snap.router_mac or "N/A"
                ssid = "Location Denied" if snap.location_denied else (snap.ssid or "N/A")
                signal_strength = f"{snap.signal_strength}%" if snap.signal_strength is not None else "N/A"

                print(
                    f"[{snap.interface}] ({snap.status.name}) @ {ts}\n"
                    f"  SSID     : {ssid}\n"
                    f"  Address  : Device={dev_ip} ({dev_mac}) | Router={rtr_ip} ({rtr_mac})\n"
                    f"  Rates    : ↓ {snap.download_bps / 1_000_000:6.2f} Mbps | ↑ {snap.upload_bps / 1_000_000:6.2f} Mbps\n"
                    f"  Counters : RX {snap.rx_bytes:,} B ({snap.rx_packets:,} pkts) | TX {snap.tx_bytes:,} B ({snap.tx_packets:,} pkts)\n"
                    f"  Quality  : Latency={lat} | Jitter={jit} | Loss={loss}\n"
                    f"  Health   : Errors (RX/TX)={snap.rx_errors}/{snap.tx_errors} | Drops (RX/TX)={snap.rx_drops}/{snap.tx_drops}"
                    f"  Signal   : {signal_strength}"
                )
            time.sleep(1.0)