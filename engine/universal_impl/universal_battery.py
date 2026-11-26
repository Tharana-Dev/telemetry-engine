from engine.models import BatterySnapshot as LegacyBatteryModel
from syspulse.battery import BatteryData, BatterySnapshot


class UniversalBatterySampler:
    """Drop-in replacement backed by native Win32 PowrProf + SetupAPI telemetry."""

    def __init__(self) -> None:
        self._sampler = BatterySnapshot()

    def get_snapshot(self) -> LegacyBatteryModel | None:
        data: BatteryData = self._sampler.snapshot()
        if not data.present:
            return None

        # Accurate hardware status (fixes conservation mode false "Charging")
        if data.charging:
            status = "Charging"
        elif data.discharging:
            status = "Discharging"
        elif data.ac_online:
            status = "Full" if (data.percent is not None and data.percent >= 99.0) else "Plugged In"
        else:
            status = "Idle"

        hours_left = (
            round(data.secs_left / 3600, 2)
            if data.secs_left is not None and data.secs_left >= 0
            else None
        )

        power_watts = (
            round(abs(data.rate_mw) / 1000, 2)
            if data.rate_mw is not None
            else None
        )

        return LegacyBatteryModel(
            online=bool(data.ac_online),
            status=status,
            capacity=int(round(data.percent)) if data.percent is not None else 0,
            power_watts=power_watts,
            hours_left=hours_left,
            health_percent=data.health_pct,
        )

    def close(self) -> None:
        self._sampler.close()
