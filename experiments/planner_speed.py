"""Computing time and search effort of each planner on the default warehouse."""

from __future__ import annotations

import time

import numpy as np

from backend.core.config import load_config
from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout
from backend.planning.astar import astar
from backend.planning.costs import CostModel, LaneRules
from backend.planning.dstar_lite import DStarLite
from backend.planning.reservations import ReservationTable
from backend.planning.sipp import sipp

if __name__ == "__main__":
    cfg = load_config()
    layout = WarehouseLayout(cfg.warehouse)
    model = CostModel(layout, cfg.planning, LaneRules(layout))
    cells = [Cell(x, y) for x in range(layout.width) for y in range(layout.height)
             if layout.is_free(Cell(x, y))]
    rng = np.random.default_rng(0)
    times: dict[str, list[float]] = {}
    effort: dict[str, list[int]] = {}

    def clock(name, fn):  # type: ignore[no-untyped-def]
        begin = time.perf_counter()
        result = fn()
        times.setdefault(name, []).append((time.perf_counter() - begin) * 1e3)
        return result

    for _ in range(200):
        a, b = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
        clock("A*", lambda a=a, b=b: astar(model, a, b, 0))
        search = clock("D* Lite, new goal", lambda a=a, b=b: DStarLite(layout, a, b))
        first = search.expanded
        effort.setdefault("D* Lite, new goal", []).append(first)
        table = ReservationTable()
        for i in range(19):  # as many peers as in the largest fleet
            p, q = (cells[j] for j in rng.choice(len(cells), 2, replace=False))
            found = astar(model, p, q, 0)
            assert found is not None
            for k, cell in enumerate(found[0][:20]):
                if cell != a:
                    table.add(cell, k * 0.7 - 0.7, k * 0.7 + 0.7, f"R{i}")

        def guide(c, s=search):  # type: ignore[no-untyped-def]
            return s.distance(c) * cfg.planning.cell_time

        plan = clock("SIPP, 19 peers", lambda a=a, b=b, t=table, g=guide:
                     sipp(model, t, a, b, 0.0, 0, heuristic=g))
        plain = clock("SIPP, 19 peers, Manhattan guide", lambda a=a, b=b, t=table:
                      sipp(model, t, a, b, 0.0, 0))
        if plan and plain:
            effort.setdefault("SIPP, 19 peers", []).append(plan.expanded)
            effort.setdefault("SIPP, 19 peers, Manhattan guide", []).append(plain.expanded)
        path = search.path()
        if path and len(path) > 4:
            block = {path[len(path) // 2]}
            clock("D* Lite, repair", lambda s=search, x=block: s.set_blocked(x))
            effort.setdefault("D* Lite, repair", []).append(search.expanded - first)
    print(f"{'planner':34s} median ms   95th pct ms   median expansions")
    for name, values in times.items():
        cells_text = f"{np.median(effort[name]):8.0f}" if name in effort else "       -"
        print(f"{name:34s} {np.median(values):9.2f} {np.percentile(values, 95):13.2f} {cells_text}")
