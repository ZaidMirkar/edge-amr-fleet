"""Random but repeatable transport jobs."""

from __future__ import annotations

from backend.core.rng import stream
from backend.environment.layout import StationKind, WarehouseLayout
from backend.task_allocation.tasks import Task


def make_tasks(
    layout: WarehouseLayout, seed: int, count: int, every: float = 0.0, inbound: float = 0.3,
    slack: float = 180.0,
) -> list[Task]:
    """``count`` tasks, all at time 0 or on average ``every`` seconds apart.

    Outbound jobs go from a storage aisle to a drop station, inbound jobs from a loading station to
    a storage aisle.
    """
    rng = stream(seed, "workload")
    drops = [s.cell for s in layout.stations_of(StationKind.DROP)]
    docks = [s.cell for s in layout.stations_of(StationKind.LOADING)]
    storage, clock, tasks = layout.storage_cells, 0.0, []
    for i in range(count):
        if every:
            clock += float(rng.exponential(every))
        shelf = storage[rng.integers(len(storage))]
        if docks and rng.random() < inbound:
            pickup, drop = docks[rng.integers(len(docks))], shelf
        else:
            pickup, drop = shelf, drops[rng.integers(len(drops))]
        mass = round(float(rng.uniform(5, 50)), 1)
        deadline = clock + slack * float(rng.uniform(0.7, 1.5))
        tasks.append(Task(f"T{i + 1:03d}", pickup, drop, mass, clock, deadline))
    return tasks
