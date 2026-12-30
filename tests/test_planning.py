import heapq
import itertools

import numpy as np
import pytest

from backend.core.config import load_config
from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout
from backend.planning.astar import astar
from backend.planning.costs import DIRS, EAST, WEST, CostModel, LaneRules
from backend.planning.dstar_lite import INF, DStarLite
from backend.planning.reservations import FOREVER, ReservationTable
from backend.planning.sipp import schedule, sipp


@pytest.fixture(scope="module")
def layout(cfg):
    return WarehouseLayout(cfg.warehouse)


@pytest.fixture(scope="module")
def rules(layout):
    return LaneRules(layout)


def free_cells(layout):
    return [Cell(x, y) for x in range(layout.width) for y in range(layout.height)
            if layout.is_free(Cell(x, y))]


def dijkstra(layout, goal, blocked, start=None):
    """Reference distances in cells, by plain breadth-first search."""
    dist, frontier = {goal: 0}, [goal]
    if goal in blocked and goal != start:
        return {}
    while frontier:
        nxt = []
        for cell in frontier:
            for n in layout.neighbours(cell):
                if n not in dist and (n not in blocked or n == start):
                    dist[n] = dist[cell] + 1
                    if n not in blocked:
                        nxt.append(n)
        frontier = nxt
    return dist


def test_astar_cost_is_optimal(layout, rules, cfg):
    """Compare with uniform-cost search, which uses no heuristic at all."""
    rng, cells = np.random.default_rng(0), free_cells(layout)
    for _ in range(25):
        a, b = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
        crowd = {z: float(rng.uniform(1, 4)) for z in layout.zones}
        model = CostModel(layout, cfg.planning, rules, crowding=crowd)
        path, cost = astar(model, a, b, 1)
        assert cost == pytest.approx(astar(model, a, b, 1, heuristic=lambda c: 0.0)[1])
        assert path[0] == a and path[-1] == b
        assert all(abs(p.x - q.x) + abs(p.y - q.y) == 1 for p, q in itertools.pairwise(path))


def test_astar_avoids_blocked_cells_and_reports_no_route(layout, rules, cfg):
    aisle = layout.zones["A3"].cells
    model = CostModel(layout, cfg.planning, rules, blocked={aisle[3], aisle[5]})
    assert astar(model, Cell(5, 1), aisle[4]) is None
    assert aisle[3] not in astar(model, Cell(5, 1), aisle[6])[0]
    assert astar(model, aisle[3], Cell(5, 1)) is not None  # may leave a blocked cell


def test_keep_right_preference(layout, rules, cfg):
    model = CostModel(layout, cfg.planning, rules)
    assert rules.against(Cell(6, 11), WEST) and not rules.against(Cell(6, 11), EAST)
    east = astar(model, Cell(5, 11), Cell(20, 11))[0]
    assert {c.y for c in east} == {11}
    west = astar(model, Cell(30, 11), Cell(5, 11))[0]
    assert sum(c.y == 12 for c in west) > 20  # worth changing lane on a long drive


def test_dstar_lite_matches_reference_through_random_changes(layout):
    rng, cells = np.random.default_rng(1), free_cells(layout)
    for _ in range(12):
        start, goal = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
        blocked: set[Cell] = set()
        search = DStarLite(layout, start, goal)
        for _ in range(25):
            for i in rng.choice(len(cells), 3, replace=False):
                if cells[i] != goal:
                    blocked ^= {cells[i]}
            search.set_blocked(blocked)
            truth = dijkstra(layout, goal, blocked, search.start)
            assert search.distance(search.start) == truth.get(search.start, INF)
            path = search.path()
            if path is None:
                continue
            assert len(path) - 1 == truth[search.start] and not blocked & set(path[1:])
            for cell in cells:  # usable as a heuristic everywhere
                if cell in truth and cell not in blocked:
                    assert search.distance(cell) <= truth[cell]
            search.move_start(path[min(3, len(path) - 1)])


def test_dstar_lite_repairs_with_less_work_than_searching_again(layout):
    start, goal = Cell(1, 23), Cell(37, 0)
    repair = fresh = 0
    for zone in ("A2", "A5", "B4", "A9", "B10"):
        search = DStarLite(layout, start, goal)
        before = search.expanded
        block = {layout.zones[zone].cells[4]}
        search.set_blocked(block)
        repair += search.expanded - before
        fresh += DStarLite(layout, start, goal, block).expanded
    assert repair < 0.5 * fresh


def test_sipp_equals_astar_when_nobody_else_is_there(layout, rules, cfg):
    rng, cells = np.random.default_rng(2), free_cells(layout)
    model = CostModel(layout, cfg.planning, rules)
    for _ in range(20):
        a, b = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
        plan = sipp(model, ReservationTable(), a, b, 5.0, 0)
        assert plan.cost == pytest.approx(astar(model, a, b, 0)[1])


def brute_force_arrival(layout, model, table, start, goal, horizon, dt):
    """Reference: search over (cell, heading, every time step) for the earliest arrival."""
    move, turn, uturn = (round(t / dt) for t in (
        model.cfg.cell_time, model.cfg.turn_time, model.cfg.uturn_time))
    def free(cell, a, b):
        return not table.conflicts(cell, a * dt + 1e-6, b * dt - 1e-6)
    queue, seen = [(0, start, 0)], set()
    while queue:
        t, cell, facing = heapq.heappop(queue)
        if (t, cell, facing) in seen or t > horizon / dt:
            continue
        seen.add((t, cell, facing))
        if cell == goal:
            return t * dt
        if free(cell, t, t + 1):
            heapq.heappush(queue, (t + 1, cell, facing))
        for new, (dx, dy) in enumerate(DIRS):
            nxt = Cell(cell.x + dx, cell.y + dy)
            if not model.passable(nxt):
                continue
            spin = 0 if new == facing else uturn if (new - facing) % 4 == 2 else turn
            begin, end = t + spin, t + spin + move
            if free(cell, t, end) and free(nxt, begin, end):
                heapq.heappush(queue, (end, nxt, new))
    return None


def test_sipp_arrival_is_optimal_against_brute_force():
    """Small map, random moving traffic, no soft penalties, times on a 0.1 s grid."""
    cfg = load_config(overrides={
        "warehouse": {"aisles": 2, "rack_depth": 3, "rack_blocks": 1, "drop_stations": 1,
                      "chargers": 1, "loading_stations": 1},
        "planning": {"cell_time": 0.7, "turn_time": 1.5, "uturn_time": 2.0,
                     "wrong_way_penalty": 0.0},
    })
    layout = WarehouseLayout(cfg.warehouse)
    model, cells = CostModel(layout, cfg.planning, LaneRules(layout)), free_cells(layout)
    rng, waited = np.random.default_rng(3), 0
    for _ in range(25):
        a, b = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
        table = ReservationTable()
        for i in range(60):
            cell, begin = cells[rng.integers(len(cells))], round(float(rng.uniform(0, 15)), 1)
            if cell != a:
                table.add(cell, begin, begin + round(float(rng.uniform(0.5, 6)), 1), f"R{i}")
        plan = sipp(model, table, a, b, 0.0, 0)
        reference = brute_force_arrival(layout, model, table, a, b, 60, 0.1)
        assert plan.arrive[-1] == pytest.approx(reference, abs=0.101)
        waited += plan.cost > astar(model, a, b, 0)[1] + 0.1
    assert waited >= 5  # the traffic really did matter


def test_prioritized_plans_never_overlap(layout, rules, cfg):
    """Robots plan one after another; the resulting schedules must be free of conflicts."""
    rng, cells = np.random.default_rng(4), free_cells(layout)
    model = CostModel(layout, cfg.planning, rules)
    for _ in range(4):
        picks = [cells[i] for i in rng.choice(len(cells), 24, replace=False)]
        table, plans = ReservationTable(), []
        for i, (a, b) in enumerate(zip(picks[:12], picks[12:], strict=True)):
            plan = sipp(model, table, a, b, 0.0, 0)
            if plan is None:
                continue  # boxed in by earlier robots; prioritized planning is not complete
            plans.append(plan)
            for cell, begin, end in plan.occupancy():
                assert not table.conflicts(cell, begin + 1e-6, end - 1e-6)
                table.add(cell, begin, end, f"R{i}")
        assert len(plans) >= 9


def test_two_robots_cannot_swap_in_an_aisle(layout, rules, cfg):
    model = CostModel(layout, cfg.planning, rules)
    aisle = layout.zones["A3"].cells
    table = ReservationTable()
    path = [Cell(aisle[0].x, y) for y in range(12, 0, -1)]
    for cell, begin, end in schedule(model, ReservationTable(), path, 0.0).occupancy(1.0):
        table.add(cell, begin, end, "R02")
    assert schedule(model, table, path[::-1], 0.5) is None
    plan = sipp(model, table, Cell(aisle[0].x - 1, 1), Cell(aisle[0].x - 1, 12), 0.0, 0)
    assert plan is not None
    inside = [i for i, c in enumerate(plan.cells) if c in aisle]
    assert not inside or plan.enter[inside[0]] >= 7.0


def test_goal_must_stay_free_long_enough(layout, rules, cfg):
    model, table = CostModel(layout, cfg.planning, rules), ReservationTable()
    table.add(Cell(8, 11), 6.0, 10.0, "R02")
    assert sipp(model, table, Cell(5, 11), Cell(8, 11), 0.0, 0).arrive[-1] < 6
    assert sipp(model, table, Cell(5, 11), Cell(8, 11), 0.0, 0, stay=5.0).enter[-1] >= 10.0


def test_free_intervals():
    table = ReservationTable()
    cell = Cell(1, 1)
    assert table.free_intervals(cell) == [(-FOREVER, FOREVER)]
    table.add(cell, 2, 4, "a")
    table.add(cell, 3, 5, "b")
    table.add(cell, 8, FOREVER, "c")
    assert table.free_intervals(cell) == [(-FOREVER, 2), (5, 8)]
