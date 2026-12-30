"""Follows a list of grid cells: drive straight, stop and turn at corners."""

from __future__ import annotations

import math
from collections.abc import Sequence

from backend.core.config import RobotConfig
from backend.core.geometry import wrap_angle
from backend.core.types import Cell, Pose, VelocityCommand
from backend.environment.layout import WarehouseLayout

ARRIVED = 0.03          # metres from a cell centre that counts as being there
BRAKE_USE = 0.7         # fraction of maximum braking planned for, leaving a reserve
OFF_LINE = 0.13         # metres beside the line from which cutting the corner could touch a rack
TURN_IN_PLACE = 0.15    # radians of heading error that must be removed before driving


class PathTracker:
    """``index`` is the last path cell whose centre has been reached."""

    def __init__(self, layout: WarehouseLayout, robot: RobotConfig, cruise: float) -> None:
        self.layout = layout
        self.robot = robot
        self.cruise = min(cruise, robot.max_speed)
        self.path: list[Cell] = []
        self.index = 0
        self._centring = False

    def set_path(self, path: Sequence[Cell]) -> None:
        """Start a new path. Its first cell must be the one the robot is in or heading into."""
        for a, b in zip(path, path[1:], strict=False):
            if abs(a.x - b.x) + abs(a.y - b.y) != 1:
                raise ValueError(f"{a} and {b} are not neighbours")
        self.path = list(path)
        self.index = 0

    @property
    def remaining(self) -> list[Cell]:
        """Cells still to be reached, in order."""
        return self.path[self.index + 1:]

    @property
    def done(self) -> bool:
        return self.index >= len(self.path) - 1

    def step(self, pose: Pose, v: float, limit: int, speed_cap: float) -> VelocityCommand:
        """Drive towards path cell number ``limit``, the furthest one we may enter."""
        limit = min(limit, len(self.path) - 1)
        self._advance(pose, v, limit)
        if not self.path:
            return VelocityCommand()
        if self.index >= limit:
            return self._hold(pose, v)
        here, nxt = self.path[self.index], self.path[self.index + 1]
        ux, uy = nxt.x - here.x, nxt.y - here.y
        end = self._straight_end(limit)
        ex, ey = self.layout.centre(self.path[end])
        ahead = (ex - pose.x) * ux + (ey - pose.y) * uy
        side = (pose.y - ey) * ux - (pose.x - ex) * uy  # positive when left of the line
        if self._centring or (abs(side) > OFF_LINE and abs(v) < 0.1):
            return self._centre(pose, v, here, speed_cap)
        heading = math.atan2(uy, ux) - math.atan(1.5 * side)
        error = wrap_angle(heading - pose.theta)
        if abs(error) > 0.6 and abs(v) > 0.1:
            return VelocityCommand()  # brake in a straight line first; turning now would swerve
        if abs(error) > TURN_IN_PLACE and abs(v) < 0.3:
            return VelocityCommand(0.0, self._turn_rate(error))
        speed = min(self.cruise, speed_cap, math.sqrt(2 * BRAKE_USE * self.robot.max_brake *
                                                      max(0.0, ahead)))
        return VelocityCommand(max(speed, 0.02 if ahead > 0 else 0.0), 3.0 * error)

    def _centre(self, pose: Pose, v: float, cell: Cell, speed_cap: float) -> VelocityCommand:
        """Go to the centre of the cell we stand in before leaving it sideways.

        Needed after a restart between two cells. The robot got there along a lane, so the way back
        to the centre is clear of racks.
        """
        x, y = self.layout.centre(cell)
        distance = math.hypot(x - pose.x, y - pose.y)
        self._centring = distance > ARRIVED
        if not self._centring:
            return VelocityCommand()
        error = wrap_angle(math.atan2(y - pose.y, x - pose.x) - pose.theta)
        if abs(error) > TURN_IN_PLACE:
            return VelocityCommand(0.0, self._turn_rate(error) if abs(v) < 0.1 else 0.0)
        speed = min(0.4, speed_cap, math.sqrt(2 * 0.3 * distance))
        return VelocityCommand(speed, 3.0 * error)

    def _hold(self, pose: Pose, v: float) -> VelocityCommand:
        """Stand still at a cell centre, already turning towards the next cell if there is one."""
        if self.index + 1 < len(self.path) and abs(v) < 0.05:
            here, nxt = self.path[self.index], self.path[self.index + 1]
            error = wrap_angle(math.atan2(nxt.y - here.y, nxt.x - here.x) - pose.theta)
            if abs(error) > 0.02:
                return VelocityCommand(0.0, self._turn_rate(error))
        return VelocityCommand()

    def _turn_rate(self, error: float) -> float:
        rate = math.sqrt(2 * 0.5 * self.robot.max_turn_accel * abs(error))
        return math.copysign(min(rate, self.robot.max_turn_rate), error)

    def _straight_end(self, limit: int) -> int:
        """Last cell of the straight run that starts at ``index``."""
        a, b = self.path[self.index], self.path[self.index + 1]
        step, end = (b.x - a.x, b.y - a.y), self.index + 1
        while end < limit:
            c, d = self.path[end], self.path[end + 1]
            if (d.x - c.x, d.y - c.y) != step:
                break
            end += 1
        return end

    def _advance(self, pose: Pose, v: float, limit: int) -> None:
        while self.index < limit:
            here, nxt = self.path[self.index], self.path[self.index + 1]
            ux, uy = nxt.x - here.x, nxt.y - here.y
            cx, cy = self.layout.centre(nxt)
            ahead = (cx - pose.x) * ux + (cy - pose.y) * uy
            stops_here = self._straight_end(limit) == self.index + 1
            if stops_here:
                if ahead > ARRIVED or abs(v) > 0.25:
                    return
            elif ahead > 0:
                return
            self.index += 1
