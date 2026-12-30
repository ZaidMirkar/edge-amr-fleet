"""A* over (cell, heading). Ignores other robots."""

from __future__ import annotations

import heapq
from collections.abc import Callable, Mapping

from backend.core.types import Cell
from backend.planning.costs import DIRS, CostModel

Heuristic = Callable[[Cell], float]


def manhattan(goal: Cell, cell_time: float) -> Heuristic:
    """Never overestimates, because every move takes at least ``cell_time``."""
    return lambda c: (abs(c.x - goal.x) + abs(c.y - goal.y)) * cell_time


def astar(
    model: CostModel, start: Cell, goal: Cell, heading: int | None = None,
    heuristic: Heuristic | None = None,
) -> tuple[list[Cell], float] | None:
    """Cheapest path and its cost, or None if the goal cannot be reached.

    The start cell may itself be blocked, so a robot can always plan its way out.
    """
    h = heuristic or manhattan(goal, model.move_time())
    first = (start, heading)
    best: dict[tuple[Cell, int | None], float] = {first: 0.0}
    parent: dict[tuple[Cell, int | None], tuple[Cell, int | None]] = {}
    queue = [(h(start), 0, first)]
    count, closed = 0, set()
    while queue:
        _, _, state = heapq.heappop(queue)
        if state in closed:
            continue
        closed.add(state)
        cell, facing = state
        if cell == goal:
            return _unwind(parent, state), best[state]
        for new, (dx, dy) in enumerate(DIRS):
            nxt = Cell(cell.x + dx, cell.y + dy)
            if not model.passable(nxt):
                continue
            step = model.turn_time(facing, new) + model.move_time() + model.penalty(nxt, new)
            cost, key = best[state] + step, (nxt, new)
            if cost < best.get(key, float("inf")) - 1e-12:
                best[key], parent[key] = cost, state
                count += 1
                heapq.heappush(queue, (cost + h(nxt), count, key))
    return None


def _unwind(
    parent: Mapping[tuple[Cell, int | None], tuple[Cell, int | None]],
    state: tuple[Cell, int | None],
) -> list[Cell]:
    path = [state[0]]
    while state in parent:
        state = parent[state]
        path.append(state[0])
    return path[::-1]
