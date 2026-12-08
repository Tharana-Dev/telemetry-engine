import threading
import time
from collections import deque
from PySide6.QtCore import QObject, Signal

from engine.logger import logger
from ui.models.get_sampler import get_sampler
from ui.models.worker_return_models import DashboardSnapshot


class DashboardDataCollector(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self._data_queue = deque(maxlen=100)

        try:
            self._data = get_sampler()
        except Exception as e:
            logger.error(f"Failed to initialize collector: {e}")
            self._data = None

    def work(self):
        if self._data is None:
            self.finished.emit()
            return

        time.sleep(2.0)  # Startup spike wait

        self._data.get_cpu_snapshot()
        self._data.get_disk_io_snapshot()
        self._data.get_network_snapshot()
        self._data.get_battery_snapshot()
        self._data.get_disk_space_snapshot()
        self._data.get_thermal_snapshot()
        time.sleep(0.1)

        while not self._stop_event.is_set():
            cpu = self._data.get_cpu_snapshot()
            mem = self._data.get_memory_snapshot()
            disk_io_list = self._data.get_disk_io_snapshot()
            net_list = self._data.get_network_snapshot()
            thermal = self._data.get_thermal_snapshot()
            battery = self._data.get_battery_snapshot()
            disk_space = self._data.get_disk_space_snapshot()

            # CPU & Thermal
            cpu_name = thermal.cpu_name if thermal else None
            cpu_usage = cpu.usage_pct if cpu else None
            cpu_freq = cpu.current_freq_mhz if cpu else None
            cpu_temp = thermal.cpu_temp if thermal else None
            board_vendor = thermal.board_vendor if thermal else None

            # Memory
            ram_total = mem.total_gb if mem else None
            ram_used = mem.used_gb if mem else None
            ram_pct = mem.used_pct if mem else None

            # GPU
            igpu_obj = (
                next((g for g in thermal.gpus if g.is_igpu is True), None)
                if thermal and thermal.gpus
                else None
            )
            igpu = igpu_obj.name if igpu_obj else (thermal.igpu_name if thermal else None)
            igpu_temp = igpu_obj.temperature_c if igpu_obj else None
            igpu_usage = igpu_obj.utilization_pct if igpu_obj else None

            dgpu_obj = (
                next((g for g in thermal.gpus if g.is_igpu is False), None)
                if thermal and thermal.gpus
                else None
            )
            dgpu = dgpu_obj.name if dgpu_obj else None
            gpu_temp = dgpu_obj.temperature_c if dgpu_obj else None
            gpu_usage = dgpu_obj.utilization_pct if dgpu_obj else None
            gpu_power = dgpu_obj.power_w if dgpu_obj else None


            # Battery
            batt_cap = battery.capacity if battery else None
            batt_status = battery.status if battery else None
            batt_online = battery.online if battery else None
            batt_health = battery.health_percent if battery else None
            batt_watts = battery.power_watts if battery else None

            # Disk I/O (Sum all disks to get total system I/O)
            d_read = 0.0
            d_write = 0.0
            if disk_io_list:
                for d in disk_io_list:
                    if d.read_bps:
                        d_read += d.read_bps
                    if d.write_bps:
                        d_write += d.write_bps

            # Disk Space
            d_used_pct = disk_space.percent if disk_space else None
            d_free_gb = (
                (disk_space.free_bytes / (1024**3))
                if disk_space and disk_space.free_bytes
                else None
            )

            # Network (Prefer connected interface with highest throughput)
            n_status, n_down, n_up, n_lat = None, None, None, None
            if net_list:
                connected = [n for n in net_list if n.status == "CONNECTED"]
                pool = connected if connected else net_list
                active_net = max(
                    pool, key=lambda x: (x.download_bps or 0) + (x.upload_bps or 0)
                )
                n_status = active_net.status
                n_down = active_net.download_bps
                n_up = active_net.upload_bps
                n_lat = active_net.latency_ms

            dashboard = DashboardSnapshot(
                cpu_name=cpu_name,
                cpu_usage_pct=cpu_usage,
                cpu_freq_mhz=cpu_freq,
                cpu_temp=cpu_temp,
                board_vendor=board_vendor,
                ram_total_gb=ram_total,
                ram_used_gb=ram_used,
                ram_used_pct=ram_pct,
                igpu_name=igpu,
                igpu_temp=igpu_temp,
                igpu_usage_pct=igpu_usage,
                dgpu_name=dgpu,
                gpu_temp=gpu_temp,
                gpu_usage_pct=gpu_usage,
                gpu_power_w=gpu_power,
                battery_capacity=batt_cap,
                battery_status=batt_status,
                battery_online=batt_online,
                battery_health=batt_health,
                battery_watts=batt_watts,
                disk_read_bps=d_read,
                disk_write_bps=d_write,
                disk_space_used_pct=d_used_pct,
                disk_space_free_gb=d_free_gb,
                net_status=n_status,
                net_download_bps=n_down,
                net_upload_bps=n_up,
                net_latency_ms=n_lat,
            )

            self._data_queue.append(dashboard)
            self._stop_event.wait(0.25)

        self.finished.emit()

    def drain_pending_snapshots(self) -> list[DashboardSnapshot]:
        """Called by the UI Timer. Empties the deque and returns all snapshots."""
        pending = []
        while self._data_queue:
            pending.append(self._data_queue.popleft())
        return pending
