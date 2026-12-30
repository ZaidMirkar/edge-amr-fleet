"""Scripted driver used to exercise the simulator before real agents exist.

It cheats by reading the true pose and it does not avoid anything. It must never be used as an
agent or in an experiment.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence

from backend.agents.agent import AgentOutput
from backend.agents.localization import Localizer
from backend.agents.perception import Perception
from backend.agents.tracking import PathTracker
from backend.collision_avoidance.shield import SafetyShield
from backend.core.config import Config
from backend.core.geometry import wrap_angle
from backend.core.types import ActuatorCommand, Cell, Pose, SensorFrame, VelocityCommand
from backend.environment.layout import WarehouseLayout
from backend.simulation.world import World


def bfs_path(layout: WarehouseLayout, start: Cell, goal: Cell) -> list[Cell]:
    """Route with the fewest cells, ignoring everything that moves."""
    parent: dict[Cell, Cell | None] = {start: None}
    queue = deque([start])
    while queue and goal not in parent:
        cell = queue.popleft()
        for nxt in layout.neighbours(cell):
            if nxt not in parent:
                parent[nxt] = cell
                queue.append(nxt)
    if goal not in parent:
        raise ValueError(f"no route from {start} to {goal}")
    path: list[Cell] = []
    step: Cell | None = goal
    while step is not None:
        path.append(step)
        step = parent[step]
    path.reverse()
    return path


def full_route(layout: WarehouseLayout, stops: Sequence[Cell]) -> list[Cell]:
    """Every cell of the routes joining the stops."""
    route = [stops[0]]
    for a, b in zip(stops, stops[1:], strict=False):
        route.extend(bfs_path(layout, a, b)[1:])
    return route


def bfs_route(layout: WarehouseLayout, start: Cell, goal: Cell) -> list[Cell]:
    """The same route reduced to its corners."""
    path = bfs_path(layout, start, goal)
    corners = [
        b for a, b, c in zip(path, path[1:], path[2:], strict=False)
        if (b.x - a.x, b.y - a.y) != (c.x - b.x, c.y - b.y)
    ]
    return [start, *corners, goal]


class ScriptedDriver:
    """Turn towards the next waypoint, drive to it, repeat."""

    def __init__(self, world: World, robot_id: str, stops: Sequence[Cell]) -> None:
        self._body = world.robots[robot_id]
        self._robot = world.cfg.robot
        self._layout = world.layout
        self._route: deque[tuple[float, float]] = deque()
        for a, b in zip(stops, stops[1:], strict=False):
            self._route.extend(world.layout.centre(c) for c in bfs_route(world.layout, a, b)[1:])

    @property
    def done(self) -> bool:
        return not self._route

    def step(self, frame: SensorFrame) -> VelocityCommand:
        pose = self._body.pose
        if self._route and math.dist(pose[:2], self._route[0]) < 0.03 and abs(self._body.v) < 0.1:
            self._route.popleft()
        if not self._route:
            return VelocityCommand()
        gx, gy = self._route[0]
        dist = math.hypot(gx - pose.x, gy - pose.y)
        error = wrap_angle(math.atan2(gy - pose.y, gx - pose.x) - pose.theta)
        turn = math.copysign(math.sqrt(2 * 0.5 * self._robot.max_turn_accel * abs(error)), error)
        turn = max(-self._robot.max_turn_rate, min(self._robot.max_turn_rate, turn))
        if dist < 0.1:
            return VelocityCommand(0.5 * dist * math.cos(error), 0.0)
        if abs(error) > 0.05 and abs(self._body.v) < 0.05:
            return VelocityCommand(0.0, turn)
        speed = min(self._robot.max_speed, math.sqrt(2 * 0.7 * self._robot.max_brake * dist))
        return VelocityCommand(speed * max(0.0, math.cos(error)), 2.0 * error)


class RouteFollower:
    """The onboard driving stack without any coordination: it follows a fixed route.

    Used to measure localization and driving, and to test the safety shield on its own.
    """

    def __init__(self, robot_id: str, cfg: Config, start: Pose, boot: int = 0) -> None:
        self.id, self.cfg = robot_id, cfg
        self.layout = WarehouseLayout(cfg.warehouse)
        self.localizer = Localizer(start, cfg.sensors)
        self.perception = Perception(
            self.layout, cfg.agent.obstacle_confirm, cfg.simulation.scan_hz
        )
        self.tracker = PathTracker(self.layout, cfg.robot, cfg.agent.cruise_speed)
        self.shield = SafetyShield(cfg.robot, cfg.agent)

    @property
    def pose(self) -> Pose:
        return self.localizer.pose

    def step(self, frame: SensorFrame, inbox: Sequence[bytes] = ()) -> AgentOutput:
        self.localizer.predict(frame.odometry)
        if frame.pose_fix is not None:
            self.localizer.correct(frame.pose_fix)
        if frame.scan is not None:
            self.localizer.match_scan(frame.scan, self.layout)
            self.perception.update(self.pose, frame.scan)
        view = self.perception
        limit = self.shield.limit(self.pose, view.points, view.foreign)
        last = len(self.tracker.path) - 1
        wanted = self.tracker.step(self.pose, frame.odometry.v, last, self.cfg.robot.max_speed)
        return AgentOutput(ActuatorCommand(VelocityCommand(min(wanted.v, limit), wanted.w)))
