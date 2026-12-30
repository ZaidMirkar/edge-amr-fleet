"""People who walk through the hall. They go around racks, obstacles, robots and each other."""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence

import numpy as np

from backend.core.geometry import disc_cell_clearance
from backend.core.types import BoolArray, Cell
from backend.environment.obstacles import XY, Disc, MovingObstacle

PATIENCE = 2.5      # seconds in front of something before looking for another way
REST = 1.0          # seconds at each end
ROOM = 0.05         # metres kept to racks when cutting across a lane
KEEP = 0.5          # metres kept to a robot or person straight ahead
ACCELERATION = 1.2
CARE = 0.3          # metres kept beside a robot that is coming


class NoWay(ValueError):
    """The places are not connected for a person on foot."""


def braking_path(robot: Disc) -> tuple[XY, float]:
    """Direction and length of the floor a moving robot needs to stop, with some to spare."""
    speed = math.hypot(robot.vx, robot.vy)
    if speed < 0.05:
        return (0.0, 0.0), 0.0
    return (robot.vx / speed, robot.vy / speed), 0.4 + 0.4 * speed + speed * speed / 2


def beside_path(robot: Disc, x: float, y: float) -> float:
    """Distance from a point to the middle of a robot's braking path."""
    (ux, uy), length = braking_path(robot)
    dx, dy = x - robot.x, y - robot.y
    along = min(length, max(0.0, dx * ux + dy * uy))
    return math.hypot(dx - along * ux, dy - along * uy)


def nearest_free(blocked: BoolArray, cell: Cell) -> Cell:
    """The cell itself, or the closest one that is not a rack, wall or obstacle."""
    free = np.argwhere(~blocked)
    if not len(free):
        raise NoWay("there is no free floor")
    best = free[int(np.argmin(np.hypot(free[:, 0] - cell.x, free[:, 1] - cell.y)))]
    return Cell(int(best[0]), int(best[1]))


def find_way(blocked: BoolArray, start: Cell, goal: Cell) -> list[Cell] | None:
    """Shortest way in steps between neighbouring cells, without the start."""
    if goal != start and blocked[goal]:
        return None
    came: dict[Cell, Cell] = {start: start}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell == goal:
            way = []
            while cell != start:
                way.append(cell)
                cell = came[cell]
            return way[::-1]
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nxt = Cell(cell.x + dx, cell.y + dy)
            inside = 0 <= nxt.x < blocked.shape[0] and 0 <= nxt.y < blocked.shape[1]
            if inside and nxt not in came and not blocked[nxt]:
                came[nxt] = cell
                queue.append(nxt)
    return None


class Person(MovingObstacle):
    """Walks between two or more places and back again, for ever.

    ``blocked`` is the world's live map, so an obstacle that is dropped in the way is noticed. If a
    robot or another person stands in the way, the person waits, then goes around, and turns back
    if there is no other way.
    """

    def __init__(self, id: str, stops: Sequence[XY], blocked: BoolArray, cell_size: float = 1.0,
                 speed: float = 0.6, radius: float = 0.25) -> None:
        super().__init__(id, list(stops), speed, radius)
        self._map, self._size = blocked, cell_size
        self._known = blocked.copy()
        self._way: list[XY] = []
        self._v = self._waited = self._rest = 0.0
        for a, b in zip(self.waypoints, self.waypoints[1:], strict=False):
            if blocked[self._cell(a)] or find_way(blocked, self._cell(a), self._cell(b)) is None:
                raise NoWay("there is no way on foot between these places")
        self._plan(self._known)

    def next_position(self, dt: float, robots: Iterable[Disc]) -> XY:
        others = list(robots)
        if not np.array_equal(self._map, self._known):  # something was dropped or cleared
            self._known = self._map.copy()
            self._plan(self._known)
        if self._rest > 0:
            self._rest -= dt
            return self._stand()
        if not self._way:
            if math.dist((self.x, self.y), self.waypoints[self._target]) < 1e-6:
                self._advance_target()
                self._rest = REST
            else:  # shut in, or something was dropped on the goal; try the other place later
                self._advance_target()
                self._rest = REST
            self._plan(self._known)
            return self._stand()
        tx, ty = self._way[0]
        dist = math.dist((self.x, self.y), (tx, ty))
        if dist < 1e-9:
            self._way.pop(0)
            return self.x, self.y
        ux, uy = (tx - self.x) / dist, (ty - self.y) / dist
        if any(self._in_the_way(o, ux, uy) for o in others):
            self._waited += dt
            if self._waited > PATIENCE:
                self._waited = 0.0
                self._go_around(others)
            return self._stand()
        speed = min(self.speed, self._v + ACCELERATION * dt)
        travel = min(speed * dt, dist)
        nxt = self.x + ux * travel, self.y + uy * travel
        if any(self._steps_in_front(o, nxt) for o in others):
            return self._stand()  # lets the robot pass
        self._waited = max(0.0, self._waited - dt)
        self._v = speed
        return nxt

    def move_to(self, x: float, y: float) -> None:
        self.x, self.y = x, y

    def _stand(self) -> XY:
        self._v = 0.0
        return self.x, self.y

    def _steps_in_front(self, robot: Disc, nxt: XY) -> bool:
        """Whether the step leads into, or further into, the way of a robot that is coming."""
        if math.hypot(robot.vx, robot.vy) < 0.05:
            return False
        gap = beside_path(robot, *nxt) - robot.radius - self.radius
        return gap < CARE and beside_path(robot, *nxt) < beside_path(robot, self.x, self.y)

    def _in_the_way(self, other: Disc, ux: float, uy: float) -> bool:
        ox, oy, reach = other[0] - self.x, other[1] - self.y, other[2] + self.radius
        ahead, beside = ox * ux + oy * uy, abs(ox * uy - oy * ux)
        return ahead > 0 and beside < reach + 0.1 and math.hypot(ox, oy) - reach < KEEP

    def _go_around(self, others: Iterable[Disc]) -> None:
        """Another way to the same place, else back to where we came from."""
        occupied = self._known.copy()
        here = self._cell((self.x, self.y))
        for x, y, radius, _, _ in others:
            if math.dist((x, y), (self.x, self.y)) > 6.0:
                continue
            near = self._cell((x, y))
            for cx in range(near.x - 1, near.x + 2):
                for cy in range(near.y - 1, near.y + 2):
                    inside = 0 <= cx < occupied.shape[0] and 0 <= cy < occupied.shape[1]
                    if inside and (cx, cy) != here and disc_cell_clearance(
                            x, y, radius, cx, cy, self._size) < 0:
                        occupied[cx, cy] = True
        if self._plan(occupied):
            return
        self._advance_target()
        if not self._plan(occupied):
            self._advance_target()
            self._plan(self._known)

    def _plan(self, blocked: BoolArray) -> bool:
        cells = find_way(blocked, self._cell((self.x, self.y)),
                         self._cell(self.waypoints[self._target]))
        self._way = []
        if cells is None:
            return False
        # Via the middle of the present cell, unless a later point can be reached directly.
        points = [self._centre(self._cell((self.x, self.y))), *(self._centre(c) for c in cells)]
        points[-1] = self.waypoints[self._target]
        at, i = (self.x, self.y), 0
        while i < len(points):
            far = i
            while far + 1 < len(points) and self._clear(blocked, at, points[far + 1]):
                far += 1
            at = points[far]
            self._way.append(at)
            i = far + 1
        return True

    def _clear(self, blocked: BoolArray, a: XY, b: XY) -> bool:
        """Whether a straight walk keeps away from everything that is blocked."""
        steps = max(1, math.ceil(math.dist(a, b) / 0.1))
        reach = self.radius + ROOM
        for k in range(steps + 1):
            x, y = (a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
            if clearance(blocked, x, y, reach, self._size) < 0:
                return False
        return True

    def _cell(self, at: XY) -> Cell:
        return Cell(int(at[0] // self._size), int(at[1] // self._size))

    def _centre(self, cell: Cell) -> XY:
        return (cell.x + 0.5) * self._size, (cell.y + 0.5) * self._size


def clearance(blocked: BoolArray, x: float, y: float, radius: float, size: float) -> float:
    """Gap between a disc and the nearest blocked cell or the edge of the map, at most 1 cell."""
    width, height = blocked.shape
    gap = min(x - radius, y - radius, width * size - x - radius, height * size - y - radius, size)
    cx, cy = int(x // size), int(y // size)
    for i in range(max(0, cx - 1), min(width, cx + 2)):
        for j in range(max(0, cy - 1), min(height, cy + 2)):
            if blocked[i, j]:
                gap = min(gap, disc_cell_clearance(x, y, radius, i, j, size))
    return gap
