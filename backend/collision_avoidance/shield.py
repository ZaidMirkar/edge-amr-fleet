"""Last line of defence: limits speed so the robot can always stop in the space it can see.

It needs only the robot's own lidar. It never steers and never increases speed.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from backend.core.config import AgentConfig, RobotConfig
from backend.core.types import BoolArray, FloatArray, Pose


def stopping_distance(v: float, brake: float, reaction: float) -> float:
    """d = v t_r + v^2 / (2 a)"""
    return v * reaction + v * v / (2 * brake)


def safe_speed(gap: float, brake: float, reaction: float) -> float:
    """Highest speed whose stopping distance fits in ``gap`` (inverse of stopping_distance)."""
    if gap <= 0:
        return 0.0
    return -brake * reaction + math.sqrt((brake * reaction) ** 2 + 2 * brake * gap)


class SafetyShield:
    def __init__(self, robot: RobotConfig, cfg: AgentConfig) -> None:
        self.robot = robot
        self.cfg = cfg

    def limit(
        self,
        pose: Pose,
        points: FloatArray,
        foreign: BoolArray,
        receding: Sequence[tuple[float, float]] = (),
        extra_width: float = 0.0,
    ) -> float:
        """Highest safe forward speed.

        ``receding`` lists robots known not to be coming towards us. Any other object that is not on
        the map might be approaching and need as much braking distance as we do, so only half of the
        gap to it may be used.
        """
        if len(points) == 0:
            return self.robot.max_speed
        rel = points - np.array([pose.x, pose.y])
        c, s = math.cos(pose.theta), math.sin(pose.theta)
        ahead = rel[:, 0] * c + rel[:, 1] * s
        side = np.abs(rel[:, 1] * c - rel[:, 0] * s)
        radius, cfg = self.robot.radius, self.cfg
        in_front = ahead > 0
        speed = self.robot.max_speed

        rack = in_front & ~foreign & (side < radius + 0.02)
        if rack.any():
            gap = self._gap(ahead[rack], side[rack]) - cfg.static_margin
            speed = min(speed, safe_speed(gap, self.robot.max_brake, cfg.reaction_time))

        other = in_front & foreign & (side < radius + cfg.shield_side_margin + extra_width)
        if other.any():
            share = np.full(int(other.sum()), 0.5)
            where = points[other]
            for x, y in receding:
                share[np.hypot(where[:, 0] - x, where[:, 1] - y) < radius + 0.25] = 1.0
            gaps = ahead[other] - radius - cfg.foreign_margin
            gap = float((gaps * share).min())
            speed = min(speed, safe_speed(gap, self.robot.max_brake, cfg.reaction_time))
        return max(0.0, speed)

    def _gap(self, ahead: FloatArray, side: FloatArray) -> float:
        """Free distance until the front of the disc touches the nearest point."""
        front = np.sqrt(np.maximum(0.0, self.robot.radius**2 - side**2))
        return float((ahead - front).min())
