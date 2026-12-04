from engine.models import CpuSnapshot
from syspulse.cpu import CPUSnapshot as dll_snap


class UniversalCpuSampler:
    def __init__(self) -> None:
        self._sampler = dll_snap()
        # Prime both GetSystemTimes and PDH baselines on startup
        self._sampler.snapshot()

    def get_snapshot(self) -> CpuSnapshot:
        try:
            data = self._sampler.snapshot()
            usage = round(data.usage_pct, 1) if data.usage_pct is not None else None
            return CpuSnapshot(
                usage_pct=usage,
                current_freq_mhz=data.current_freq_mhz,
                base_freq_mhz=data.base_freq,
            )
        except (OSError, RuntimeError):
            return CpuSnapshot(
                usage_pct=None,
                current_freq_mhz=None,
                base_freq_mhz=None,
            )

    def close(self) -> None:
        self._sampler.close()

    def __del__(self) -> None:
        self.close()
