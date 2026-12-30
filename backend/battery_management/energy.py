"""The robot's own energy estimates. They use the same physics as the simulator but only planned
trips, so they are predictions that can be wrong."""

from __future__ import annotations

from backend.core.config import BatteryConfig, Config

GRAVITY = 9.81
JOULES_PER_WH = 3600.0


class EnergyModel:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.battery: BatteryConfig = cfg.battery

    def trip(self, seconds: float, payload: float) -> float:
        """Energy in Wh for a trip expected to take ``seconds``.

        Assumes top speed throughout, plus one acceleration to top speed every ten seconds. Both
        overestimate slightly, which is the safe direction.
        """
        robot, battery = self.cfg.robot, self.battery
        mass = robot.mass + payload
        rolling = mass * battery.rolling_resistance * GRAVITY * robot.max_speed
        starting = 0.5 * mass * robot.max_speed**2 / 10.0
        watts = battery.idle_power + (rolling + starting) / battery.efficiency
        return watts * seconds / JOULES_PER_WH

    def stored(self, soc: float) -> float:
        return soc * self.battery.capacity_wh

    def can_afford(self, soc: float, needed: float, reserve: float) -> bool:
        """E_now - E_needed >= E_reserve"""
        return self.stored(soc) - needed >= reserve * self.battery.capacity_wh
