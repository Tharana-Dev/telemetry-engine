import sys
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import NetworkWorkerSnapshot


class NetworkWorker(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self._data_queue: deque[list[NetworkWorkerSnapshot]] = deque(maxlen=600)

        try:
            self._data = get_sampler()
        except Exception as e:
            logger.error(f"Failed to initialize collector: {e}")
            self._data = None

    def work(self):
        if self._data is None:
            self.finished.emit()
            return

        # Prime initial delta counters
        self._data.get_network_snapshot()
        time.sleep(0.2)

        # LinuxNetworkSampler returns bytes/sec; syspulse returns bits/sec
        scale = 8.0 if sys.platform.startswith("linux") else 1.0

        while not self._stop_event.is_set():
            net_list = self._data.get_network_snapshot()

            if net_list:
                batch: list[NetworkWorkerSnapshot] = []
                for net in net_list:
                    down_bps = (net.download_bps * scale) if net.download_bps is not None else None
                    up_bps = (net.upload_bps * scale) if net.upload_bps is not None else None

                    batch.append(
                        NetworkWorkerSnapshot(
                            interface=net.interface,
                            status=net.status,
                            download_bps=down_bps,
                            upload_bps=up_bps,
                            rx_bytes=net.rx_bytes,
                            tx_bytes=net.tx_bytes,
                            rx_packets=net.rx_packets,
                            tx_packets=net.tx_packets,
                            total_bytes=net.total_bytes,
                            latency_ms=net.latency_ms,
                            jitter_ms=net.jitter_ms,
                            packet_loss_pct=net.packet_loss_pct,
                            rx_errors=net.rx_errors,
                            tx_errors=net.tx_errors,
                            rx_drops=net.rx_drops,
                            tx_drops=net.tx_drops,
                            device_ip=net.device_ip,
                            device_mac=net.device_mac,
                            router_ip=net.router_ip,
                            router_mac=net.router_mac,
                            ssid=net.ssid,
                            signal_strength=net.signal_strength,
                            location_denied=net.location_denied,
                        )
                    )
                self._data_queue.append(batch)

            self._stop_event.wait(0.25)

        self.finished.emit()

    def drain_pending_snapshots(self) -> list[list[NetworkWorkerSnapshot]]:
        pending = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._data is not None and hasattr(self._data, "close"):
            self._data.close()
