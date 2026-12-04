from engine.models import BatterySnapshot
from syspulse.battery import BatteryData
from syspulse.battery import BatterySnapshot as _BatterySampler


class UniversalBatterySampler:
    """Native Win32 battery sampler backed by syspulse (PowrProf + SetupAPI)."""

    def __init__(self) -> None:
        self._sampler = _BatterySampler()

    def get_snapshot(self) -> BatterySnapshot | None:
        try:
            data: BatteryData = self._sampler.snapshot()
        except (OSError, RuntimeError):
            return None

        if not data.present:
            return None

        if data.charging:
            status = "Charging"
        elif data.discharging:
            status = "Discharging"
        elif data.ac_online:
            status = (
                "Full"
                if (data.percent is not None and data.percent >= 99.0)
                else "Plugged In"
            )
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

        cycles: int | str = (
            data.cycle_count
            if data.cycle_count is not None
            else "Firmware limitation"
        )

        return BatterySnapshot(
            online=bool(data.ac_online),
            status=status,
            capacity=round(data.percent, 1) if data.percent is not None else 0.0,
            power_watts=power_watts,
            hours_left=hours_left,
            health_percent=data.health_pct,
            remaining_mwh=data.remaining_capacity_mwh,
            designed_mwh=data.designed_capacity_mwh,
            full_charged_mwh=data.full_charged_capacity_mwh,
            cycle_count=cycles,
            chemistry=data.chemistry or "Unknown",
        )

    def close(self) -> None:
        self._sampler.close()

    def __del__(self) -> None:
        self.close()
