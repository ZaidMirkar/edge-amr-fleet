"""D* Lite (Koenig and Likhachev, 2002): shortest distances to a goal, repaired after changes.

It searches backwards from the goal. When a cell becomes blocked or free, only the affected part is
recomputed. Its distances guide the time-aware planner, which needs to know how far every cell is
from the goal around the blockages known right now.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable

from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout

INF = float("inf")
Key = tuple[float, float]


class DStarLite:
    """Distances count cells. ``start`` is the robot's position and may move between queries."""

    def __init__(
        self, layout: WarehouseLayout, start: Cell, goal: Cell, blocked: Iterable[Cell] = ()
    ) -> None:
        self.layout = layout
        self.goal = goal
        self.start = self._last = start
        self.blocked = set(blocked)
        self._km = 0.0
        self._g: dict[Cell, float] = {}
        self._rhs: dict[Cell, float] = {goal: 0.0}
        self._queue: list[tuple[Key, Cell]] = []
        self._open: dict[Cell, Key] = {}
        self.expanded = 0
        self._push(goal)
        self._compute()

    def _h(self, cell: Cell) -> float:
        return abs(cell.x - self.start.x) + abs(cell.y - self.start.y)

    def _key(self, cell: Cell) -> Key:
        low = min(self._g.get(cell, INF), self._rhs.get(cell, INF))
        return low + self._h(cell) + self._km, low

    def _push(self, cell: Cell) -> None:
        key = self._key(cell)
        self._open[cell] = key
        heapq.heappush(self._queue, (key, cell))

    def _cost(self, a: Cell, b: Cell) -> float:
        """Moving into or out of a blocked cell is impossible, except for the robot's own cell."""
        for cell in (a, b):
            if cell in self.blocked and cell != self.start:
                return INF
        return 1.0

    def _update(self, cell: Cell) -> None:
        if cell != self.goal:
            self._rhs[cell] = min(
                (self._cost(cell, n) + self._g.get(n, INF) for n in self.layout.neighbours(cell)),
                default=INF,
            )
        self._open.pop(cell, None)  # any copy left in the heap is now outdated
        if self._g.get(cell, INF) != self._rhs.get(cell, INF):
            self._push(cell)

    def _top(self) -> Key:
        while self._queue:
            key, cell = self._queue[0]
            if self._open.get(cell) == key:
                return key
            heapq.heappop(self._queue)
        return INF, INF

    def _compute(self) -> None:
        while self._top() < self._key(self.start) or (
            self._rhs.get(self.start, INF) != self._g.get(self.start, INF)
        ):
            if not self._queue:
                break
            key, cell = heapq.heappop(self._queue)
            del self._open[cell]
            self.expanded += 1
            current = self._key(cell)
            if key < current:
                self._push(cell)
            elif self._g.get(cell, INF) > self._rhs.get(cell, INF):
                self._g[cell] = self._rhs[cell]
                for n in self.layout.neighbours(cell):
                    self._update(n)
            else:
                self._g[cell] = INF
                self._update(cell)
                for n in self.layout.neighbours(cell):
                    self._update(n)

    def move_start(self, start: Cell) -> None:
        """The robot has moved. Cheap: queue keys are corrected by the offset km."""
        if start == self.start:
            return
        old = self.start
        self.start = start
        self._km += self._h(self._last)
        self._last = start
        for cell in (old, start):  # the robot's own cell is exempt from blocking
            if cell in self.blocked:
                self._touch(cell)
        self._compute()

    def set_blocked(self, blocked: Iterable[Cell]) -> bool:
        """Replace the set of blocked cells. Returns whether anything changed."""
        new = set(blocked)
        changed = new ^ self.blocked
        if not changed:
            return False
        self.blocked = new
        for cell in sorted(changed):
            self._touch(cell)
        self._compute()
        return True

    def _touch(self, cell: Cell) -> None:
        self._update(cell)
        for n in self.layout.neighbours(cell):
            self._update(n)

    def distance(self, cell: Cell) -> float:
        """Number of cells to the goal.

        Exact for the start cell. For others it is exact if the search has settled them, and
        otherwise a safe lower bound, so it is always valid as an A* heuristic.
        """
        g = self._g.get(cell, INF)
        if cell == self.start or (
            g == self._rhs.get(cell, INF) and g < INF and self._key(cell) <= self._top()
        ):
            return g
        return abs(cell.x - self.goal.x) + abs(cell.y - self.goal.y)

    def path(self) -> list[Cell] | None:
        """Follow decreasing distances from the start."""
        if self._g.get(self.start, INF) == INF:
            return None
        path, cell = [self.start], self.start
        while cell != self.goal:
            cell = min(
                self.layout.neighbours(cell),
                key=lambda n: (self._cost(path[-1], n) + self._g.get(n, INF), n),
            )
            path.append(cell)
        return path
