"""Differential-drive motion and battery physics for one robot."""

from __future__ import annotations

import math

from backend.core.config import BatteryConfig, RobotConfig
from backend.core.geometry import approach, wrap_angle
from backend.core.types import Pose, VelocityCommand

GRAVITY = 9.81
JOULES_PER_WH = 3600.0


def next_velocity(
    v: float, w: float, cmd: VelocityCommand, robot: RobotConfig, dt: float
) -> tuple[float, float]:
    """Move the velocities towards the command within the speed and acceleration limits."""
    target_v = max(-robot.max_speed, min(robot.max_speed, cmd.v))
    target_w = max(-robot.max_turn_rate, min(robot.max_turn_rate, cmd.w))
    if v * target_v < 0:
        target_v = 0.0  # brake to a stop before reversing
    limit = robot.max_brake if abs(target_v) < abs(v) else robot.max_accel
    return approach(v, target_v, limit * dt), approach(w, target_w, robot.max_turn_accel * dt)


def integrate(pose: Pose, v: float, w: float, dt: float) -> Pose:
    """Exact pose after moving at constant v and w for dt (a circular arc)."""
    x, y, theta = pose
    turn = w * dt
    if abs(turn) < 1e-9:
        return Pose(x + v * dt * math.cos(theta), y + v * dt * math.sin(theta), theta)
    r = v / w
    return Pose(
        x + r * (math.sin(theta + turn) - math.sin(theta)),
        y - r * (math.cos(theta + turn) - math.cos(theta)),
        wrap_angle(theta + turn),
    )


def power_draw(
    v: float, accel: float, payload: float, robot: RobotConfig, battery: BatteryConfig
) -> float:
    """Electrical power in watts: P_idle + max(0, (m + payload)(c_r g + a) v) / efficiency.

    ``accel`` is the rate of change of speed (negative while braking). There is no regenerative
    braking, and the energy of turning on the spot is ignored.
    """
    force = (robot.mass + payload) * (battery.rolling_resistance * GRAVITY + accel)
    return battery.idle_power + max(0.0, force * abs(v)) / battery.efficiency


def charge_rate(soc: float, battery: BatteryConfig) -> float:
    """Charging power in watts: constant up to ``taper_start``, then falling linearly."""
    if soc >= 1.0:
        return 0.0
    if soc <= battery.taper_start:
        return battery.charge_power
    progress = (soc - battery.taper_start) / (1.0 - battery.taper_start)
    return battery.charge_power * (1.0 - progress * (1.0 - battery.taper_floor))
