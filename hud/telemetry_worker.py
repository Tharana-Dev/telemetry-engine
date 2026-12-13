import threading

from PySide6.QtCore import QObject, Signal

from syspulse.battery import BatterySnapshot
from syspulse.cpu import CPUSnapshot
from syspulse.gpu import GpuMonitor
from syspulse.memory import virtual_memory
from syspulse.network import NetworkMonitor

from .skin_base import NetworkStatus, TelemetryState


class TelemetryWorker(QObject):
    """Background QThread worker polling syspulse at 4 Hz (250 ms) to prevent UI stalls."""

    data_ready = Signal(TelemetryState)

    def __init__(self) -> None:
        super().__init__()
        self._stop_event = threading.Event()

    def run(self) -> None:
        # Initialize native samplers once inside the background thread
        try:
            cpu_sampler = CPUSnapshot()
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            cpu_sampler = None

        try:
            battery_snapshot = BatterySnapshot()
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            battery_snapshot = None

        try:
            gpu_monitor = GpuMonitor()
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            gpu_monitor = None

        try:
            network_monitor = NetworkMonitor()
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            network_monitor = None

        while not self._stop_event.is_set():
            state = TelemetryState()

            # 1. Memory Telemetry
            try:
                mem = virtual_memory()
                state.ram_pct = int(round(mem.percent))
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                pass

            # 2. CPU Telemetry
            try:
                if cpu_sampler:
                    cpu_snap = cpu_sampler.snapshot()
                    if cpu_snap.usage_pct is not None:
                        state.cpu_pct = int(round(cpu_snap.usage_pct))
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                pass

            # 3. GPU & Thermal Telemetry (Split iGPU vs dGPU)
            try:
                if gpu_monitor:
                    gpu_snap = gpu_monitor.snapshot()
                    if gpu_snap.cpu_temp_c is not None:
                        state.cpu_temp = int(round(gpu_snap.cpu_temp_c))

                    if gpu_snap.gpu_available and gpu_snap.gpus:
                        igpu_utils = [
                            (g.utilization_pct or 0.0)
                            for g in gpu_snap.gpus
                            if g.is_igpu
                        ]
                        dgpu_utils = [
                            (g.utilization_pct or 0.0)
                            for g in gpu_snap.gpus
                            if not g.is_igpu
                        ]

                        if igpu_utils:
                            state.igpu_pct = int(round(max(igpu_utils)))
                        if dgpu_utils and not gpu_snap.eco_mode:
                            state.dgpu_pct = int(round(max(dgpu_utils)))
                            state.dgpu_active = True

                        state.gpu_pct = max(state.igpu_pct, state.dgpu_pct)

                    if gpu_snap.eco_mode:
                        state.dgpu_active = False
                        state.mode = "ECO_MODE"
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                pass

            # 4. Battery Telemetry
            try:
                if battery_snapshot:
                    bat_data = battery_snapshot.snapshot()
                    if bat_data.present and bat_data.percent is not None:
                        state.battery_pct = int(round(bat_data.percent))
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                pass

            # 5. Network Status
            try:
                if network_monitor:
                    snapshots = network_monitor.snapshot()
                    is_connected = any(
                        getattr(s.status, "value", s.status) == 1
                        or getattr(s.status, "name", "") == "UP"
                        for s in snapshots
                    )
                    state.network_status = (
                        NetworkStatus.CONNECTED
                        if is_connected
                        else NetworkStatus.DISCONNECTED
                    )
            except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                pass

            # 6. Global Mode Flag & Single-Metric Alert Callout
            spikes: list[tuple[int, str]] = []
            if state.cpu_pct > 85:
                spikes.append((state.cpu_pct, f"HIGH CPU // {state.cpu_pct}% ({state.cpu_temp}°C)"))
            if state.igpu_pct > 85:
                spikes.append((state.igpu_pct, f"HIGH iGPU // {state.igpu_pct}%"))
            if state.dgpu_active and state.dgpu_pct > 85:
                spikes.append((state.dgpu_pct, f"HIGH dGPU // {state.dgpu_pct}%"))
            if state.ram_pct > 85:
                spikes.append((state.ram_pct, f"HIGH RAM // {state.ram_pct}%"))

            if spikes:
                # Pick the single highest-usage stat to focus user attention
                spikes.sort(key=lambda item: item[0], reverse=True)
                state.mode = "HIGH_LOAD"
                state.alert_banner = spikes[0][1]
            elif state.network_status == NetworkStatus.DISCONNECTED:
                state.alert_banner = "NETWORK DISCONNECTED"
                if state.mode != "ECO_MODE":
                    state.mode = "NOMINAL"
            else:
                state.alert_banner = None
                if state.mode != "ECO_MODE":
                    state.mode = "NOMINAL"


            self.data_ready.emit(state)
            self._stop_event.wait(0.25)  # 4 Hz polling rate

        # Clean up native handles inside background thread on exit
        for sampler in (cpu_sampler, battery_snapshot, gpu_monitor, network_monitor):
            if sampler and hasattr(sampler, "close"):
                try:
                    sampler.close()
                except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
                    pass

    def stop(self) -> None:
        self._stop_event.set()
