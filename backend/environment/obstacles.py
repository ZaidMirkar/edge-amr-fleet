"""Moving obstacles, such as a person or a manually driven cart."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple

XY = tuple[float, float]


class Disc(NamedTuple):
    """Something round that others must not touch, with its velocity."""

    x: float
    y: float
    radius: float
    vx: float = 0.0
    vy: float = 0.0


@dataclass
class MovingObstacle:
    """A disc that walks along its waypoints and back again.

    With ``yields`` set it stops while a robot is close in front of it. The safety argument in the
    architecture (section 5.6) assumes that nothing drives into a robot that has already stopped,
    so ``yields=False`` deliberately breaks that assumption and is meant for stress tests.
    """

    id: str
    waypoints: list[XY]
    speed: float = 1.0
    radius: float = 0.25
    yields: bool = True
    x: float = field(init=False)
    y: float = field(init=False)
    _target: int = field(init=False, default=1)
    _direction: int = field(init=False, default=1)

    def __post_init__(self) -> None:
        if len(self.waypoints) < 2:
            raise ValueError("a moving obstacle needs at least two waypoints")
        if self.speed <= 0 or self.radius <= 0:
            raise ValueError("speed and radius must be positive")
        self.x, self.y = self.waypoints[0]

    def next_position(self, dt: float, others: Iterable[Disc]) -> XY:
        """Where it wants to be after ``dt``. ``others`` are the robots and people around it."""
        tx, ty = self.waypoints[self._target]
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist < 1e-9:
            self._advance_target()
            return self.x, self.y
        ux, uy = dx / dist, dy / dist
        if self.yields:
            for rx, ry, radius, _, _ in others:
                ox, oy = rx - self.x, ry - self.y
                gap = math.hypot(ox, oy) - radius - self.radius
                if gap < 0.5 and ox * ux + oy * uy > 0:
                    return self.x, self.y
        travel = min(self.speed * dt, dist)
        return self.x + ux * travel, self.y + uy * travel

    def move_to(self, x: float, y: float) -> None:
        self.x, self.y = x, y
        tx, ty = self.waypoints[self._target]
        if math.hypot(tx - x, ty - y) < 1e-9:
            self._advance_target()

    def _advance_target(self) -> None:
        if not 0 <= self._target + self._direction < len(self.waypoints):
            self._direction = -self._direction
        self._target += self._direction
