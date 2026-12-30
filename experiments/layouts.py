"""Builds every warehouse layout, checks that all lanes are connected and lets a fleet work in it.

    python -m experiments.layouts [NAME ...]
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from backend.core.config import DEFAULT_CONFIG, load_config
from backend.environment.layout import StationKind, WarehouseLayout
from backend.simulation.fleet import Fleet
from backend.simulation.workload import make_tasks
from experiments.parallel import pmap

FOLDER = DEFAULT_CONFIG.parent / "layouts"
RESULT = Path("documentation/results/layouts.csv")
JOBS_PER_ROBOT, LIMIT = 4, 600.0


def files() -> list[Path]:
    return [DEFAULT_CONFIG, *sorted(FOLDER.glob("*.yaml"))]


def connected(layout: WarehouseLayout) -> bool:
    """Whether every free cell can be reached from every other one."""
    free = {c for zone in layout.zones.values() for c in zone.cells}
    seen, todo = set(), [next(iter(free))]
    while todo:
        cell = todo.pop()
        if cell not in seen:
            seen.add(cell)
            todo.extend(layout.neighbours(cell))
    return seen == free


def drive(path: Path) -> dict[str, object]:
    fleet = Fleet(load_config(path, {"seed": 1}))
    layout = fleet.world.layout
    bays = layout.stations_of(StationKind.PARKING)
    robots = 3 if path.stem == "small" else 6
    for i, station in enumerate(bays[:robots], start=1):
        fleet.add_robot(f"R{i:02d}", station.cell)
    jobs = JOBS_PER_ROBOT * robots
    fleet.add_tasks(make_tasks(layout, 1, jobs))
    while fleet.world.time < LIMIT and not fleet.all_done:
        fleet.run(1)
    events = [e.kind for e in fleet.world.events]
    return {
        "layout": path.stem, "size": f"{layout.width} x {layout.height}",
        "storage": len(layout.storage_cells), "bays": len(bays),
        "connected": connected(layout), "robots": robots, "jobs": f"{len(fleet.completed)}/{jobs}",
        "time_s": round(fleet.world.time), "contacts": sum("collision" in e for e in events),
        "near": events.count("near_miss"),
        "deadlocks": sum(a.nav.deadlocks for a in fleet.agents.values()),
    }


if __name__ == "__main__":
    wanted = set(sys.argv[1:])
    if unknown := wanted - {p.stem for p in files()}:
        raise SystemExit(f"No such layout: {', '.join(sorted(unknown))}")
    rows = pmap(drive, [p for p in files() if not wanted or p.stem in wanted], 3)
    if not wanted:
        with RESULT.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print("| " + " | ".join(rows[0]) + " |\n|" + "---|" * len(rows[0]))
    for row in rows:
        print("| " + " | ".join(str(v) for v in row.values()) + " |")
