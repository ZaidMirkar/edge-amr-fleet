"""Safe Interval Path Planning (Phillips and Likhachev, 2011).

A time-aware A*. Searching every cell at every moment would be slow, so SIPP groups time into the
free gaps between other robots' reservations: within one gap, arriving earlier is never worse. The
search state is therefore (cell, heading, gap).

A moving robot covers two cells at once. A move holds the new cell from the end of the turn, and the
old cell until arrival. Two robots therefore cannot swap cells, without needing a special rule.
"""

from __future__ import annotations

import heapq
from collections.abc import Sequence
from dataclasses import dataclass

from backend.core.types import Cell
from backend.planning.astar import Heuristic, manhattan
from backend.planning.costs import DIRS, CostModel, direction
from backend.planning.reservations import FOREVER, ReservationTable

State = tuple[Cell, "int | None", int]


@dataclass(frozen=True)
class Plan:
    """``enter[i]`` is when the robot starts moving into cell i, ``arrive[i]`` when it is there."""

    cells: tuple[Cell, ...]
    enter: tuple[float, ...]
    arrive: tuple[float, ...]
    cost: float
    expanded: int = 0

    @property
    def duration(self) -> float:
        return self.arrive[-1] - self.arrive[0]

    def occupancy(self, stay: float = 0.0) -> list[tuple[Cell, float, float]]:
        """(cell, from, until) for every cell, remaining ``stay`` seconds at the end."""
        last = len(self.cells) - 1
        return [
            (c, self.enter[i], self.arrive[i + 1] if i < last else self.arrive[i] + stay)
            for i, c in enumerate(self.cells)
        ]


def _gap_at(gaps: list[tuple[float, float]], t: float) -> int | None:
    for i, (start, end) in enumerate(gaps):
        if start <= t < end:
            return i
    return None


def sipp(
    model: CostModel, table: ReservationTable, start: Cell, goal: Cell, t0: float,
    heading: int | None = None, heuristic: Heuristic | None = None, stay: float = 0.0,
    max_expansions: int = 5000,
) -> Plan | None:
    """Cheapest timed path that respects every reservation, or None.

    ``stay`` is how long the goal cell must remain free after arrival.
    """
    h = heuristic or manhattan(goal, model.move_time())
    gap = _gap_at(table.free_intervals(start), t0)
    if gap is None:
        return None
    if not any(end - max(begin, t0) > stay for begin, end in table.free_intervals(goal)):
        return None  # somebody intends to stay at the goal; no search can succeed
    first: State = (start, heading, gap)
    # Labels are (cost, arrival time). Penalties make cost differ from time, so a state may be
    # reached more cheaply but later. Both labels are kept unless one is better in both respects.
    labels: dict[State, list[tuple[float, float]]] = {first: [(0.0, t0)]}
    queue: list[tuple[float, int, float, float, State, int]] = [(h(start), 0, 0.0, t0, first, -1)]
    trail: list[tuple[Cell, float, float, int]] = []  # cell, enter, arrive, parent index
    enter_at: dict[int, float] = {0: t0}
    count = expanded = 0
    move = model.move_time()
    while queue and expanded < max_expansions:
        _, tag, cost, t, state, parent = heapq.heappop(queue)
        if (cost, t) not in labels[state]:
            continue  # a better label replaced this one
        expanded += 1
        cell, facing, gap = state
        node = len(trail)
        trail.append((cell, enter_at.pop(tag), t, parent))
        until = table.free_intervals(cell)[gap][1]
        if cell == goal and t + stay <= until:
            return _build(trail, node, cost, expanded)
        for new, (dx, dy) in enumerate(DIRS):
            nxt = Cell(cell.x + dx, cell.y + dy)
            if not model.passable(nxt):
                continue
            turn = model.turn_time(facing, new)
            extra = model.penalty(nxt, new)
            for i, (begin, end) in enumerate(table.free_intervals(nxt)):
                enter = max(t + turn, begin)
                arrive = enter + move
                if arrive > until:
                    break  # the current cell must be left before then; later gaps are worse
                if arrive >= end:
                    continue
                label = (cost + (arrive - t) + extra, arrive)
                key: State = (nxt, new, i)
                known = labels.setdefault(key, [])
                if any(c <= label[0] + 1e-9 and a <= label[1] + 1e-9 for c, a in known):
                    continue
                known[:] = [k for k in known if k[0] < label[0] or k[1] < label[1]]
                known.append(label)
                count += 1
                enter_at[count] = enter
                heapq.heappush(queue, (label[0] + h(nxt), count, *label, key, node))
    return None


def _build(
    trail: list[tuple[Cell, float, float, int]], node: int, cost: float, expanded: int
) -> Plan:
    rows = []
    while node >= 0:
        rows.append(trail[node])
        node = trail[node][3]
    rows.reverse()
    return Plan(
        tuple(r[0] for r in rows), tuple(r[1] for r in rows), tuple(r[2] for r in rows),
        cost, expanded,
    )


def schedule(
    model: CostModel, table: ReservationTable, path: Sequence[Cell], t0: float,
    heading: int | None = None,
) -> Plan | None:
    """Earliest timing along a fixed path, or None if a reservation makes it impossible.

    Greedy: it never backs up in time, so it may miss a schedule that waits earlier on the path.
    """
    enter, arrive, cost, t, facing = [t0], [t0], 0.0, t0, heading
    gap = _gap_at(table.free_intervals(path[0]), t0)
    if gap is None:
        return None
    until = table.free_intervals(path[0])[gap][1]
    for a, b in zip(path, path[1:], strict=False):
        new = direction(a, b)
        ready = t + model.turn_time(facing, new)
        for begin, end in table.free_intervals(b):
            start = max(ready, begin)
            if start + model.move_time() < end:
                break
        else:
            return None
        done = start + model.move_time()
        if done > until:
            return None
        cost += done - t + model.penalty(b, new)
        enter.append(start)
        arrive.append(done)
        t, facing, until = done, new, end
    return Plan(tuple(path), tuple(enter), tuple(arrive), cost)


__all__ = ["FOREVER", "Plan", "schedule", "sipp"]
