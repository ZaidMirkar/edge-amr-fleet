"""Travel times from everywhere to one cell, for estimating many trips quickly."""

from __future__ import annotations

import heapq
from functools import lru_cache

from backend.core.config import PlanningConfig, WarehouseConfig
from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout
from backend.planning.costs import DIRS, CostModel, LaneRules

INF = float("inf")


class TimeField:
    """Seconds to reach ``goal`` on the empty warehouse. Found by one search backwards from it."""

    def __init__(self, layout: WarehouseLayout, planning: PlanningConfig, goal: Cell) -> None:
        model = CostModel(layout, planning, LaneRules(layout))
        best: dict[tuple[Cell, int], float] = {(goal, h): 0.0 for h in range(4)}
        queue = [(0.0, goal, h) for h in range(4)]
        while queue:
            cost, cell, heading = heapq.heappop(queue)
            if cost > best[cell, heading]:
                continue
            # The robot came into ``cell`` driving in direction ``heading``.
            dx, dy = DIRS[heading]
            before = Cell(cell.x - dx, cell.y - dy)
            if not model.passable(before):
                continue
            step = model.move_time() + model.penalty(cell, heading)
            for old in range(4):
                total = cost + step + model.turn_time(old, heading)
                if total < best.get((before, old), INF):
                    best[before, old] = total
                    heapq.heappush(queue, (total, before, old))
        self._best = best
        self._any: dict[Cell, float] = {}
        for (cell, _), cost in best.items():
            self._any[cell] = min(cost, self._any.get(cell, INF))

    def time(self, cell: Cell, heading: int | None = None) -> float:
        if heading is None:
            return self._any.get(cell, INF)
        return self._best.get((cell, heading), INF)


@lru_cache(maxsize=2048)
def time_field(warehouse: WarehouseConfig, planning: PlanningConfig, goal: Cell) -> TimeField:
    """Cached, since it depends only on the floor plan. Every robot can compute it by itself."""
    return TimeField(_layout(warehouse), planning, goal)


@lru_cache(maxsize=4)
def _layout(warehouse: WarehouseConfig) -> WarehouseLayout:
    return WarehouseLayout(warehouse)
