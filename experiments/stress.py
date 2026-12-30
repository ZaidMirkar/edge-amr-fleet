"""Random-destination stress test: every robot always has somewhere to go.

Counts collisions, deadlocks and progress. It is much denser than normal warehouse work.
"""

from __future__ import annotations

import argparse
import collections
from typing import Any

import numpy as np

from backend.core.config import load_config
from backend.core.methods import METHODS
from backend.environment.layout import StationKind
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.fleet import Fleet
from experiments.parallel import pmap


def trial(args: tuple[int, int, float, dict[str, Any], FaultSchedule | None]) -> dict[str, Any]:
    seed, robots, seconds, overrides, faults = args
    cfg = load_config(overrides={**overrides, "seed": seed})
    fleet = Fleet(cfg, faults)
    rng = np.random.default_rng(seed)
    layout = fleet.world.layout
    parking = layout.stations_of(StationKind.PARKING)
    bays = [s.cell for s in layout.stations.values() if s.kind is not StationKind.PARKING]
    for i, k in enumerate(rng.permutation(len(parking))[:robots]):
        agent = fleet.add_robot(f"R{i + 1:02d}", parking[k].cell)
        for _ in range(200):
            agent.visit([layout.storage_cells[rng.integers(len(layout.storage_cells))]])
            agent.visit([bays[rng.integers(len(bays))]])
    still: dict[str, tuple[float, int]] = {}
    longest = 0.0
    while fleet.world.time < seconds:
        fleet.tick()
        for r, a in fleet.agents.items():
            key = (a.visited, a.tracker.index, a.nav._path_id)
            if fleet.world.robots[r].failed or still.get(r, (0, None))[1] != key:
                still[r] = (fleet.world.time, key)  # type: ignore[assignment]
            longest = max(longest, fleet.world.time - still[r][0])
    kinds = collections.Counter(e.kind for e in fleet.world.events)
    agents = fleet.agents.values()
    return {
        "seed": seed, "visits": sum(a.visited for a in agents),
        "robot_collisions": kinds["robot_collision"], "rack_collisions": kinds["rack_collision"],
        "obstacle_collisions": kinds["obstacle_collision"], "near_misses": kinds["near_miss"],
        "deadlocks": sum(a.nav.deadlocks for a in agents),
        "retreats": sum(a.nav.retreats for a in agents),
        "reroutes": sum(a.nav.reroutes for a in agents), "longest_standstill": round(longest, 1),
    }


STOP_AND_WAIT = METHODS["B0+"]
SCENARIOS: dict[str, tuple[int, dict[str, Any], list[Fault]]] = {
    "3 robots": (3, {}, []),
    "10 robots": (10, {}, []),
    "20 robots": (20, {}, []),
    "20, stop-and-wait": (20, STOP_AND_WAIT, []),
    "10, stop-and-wait": (10, STOP_AND_WAIT, []),
    "10, 30% loss": (10, {"network": {"loss": 0.3}}, []),
    "10, 50% loss in bursts": (10, {"network": {"loss": 0.5, "burst_length": 5.0}}, []),
    "10, split for 60 s": (10, {}, [
        Fault(40.0, "partition", {"groups": [["R01", "R02", "R03", "R04", "R05"]]}),
        Fault(100.0, "heal"),
    ]),
    "10, one radio off": (10, {}, [Fault(40.0, "radio_off", {"robot_id": "R03"})]),
    "10, robot dies": (10, {}, [Fault(40.0, "fail_robot", {"robot_id": "R03"})]),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=100)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--only", help="run only scenarios containing this text")
    parser.add_argument("--rows", action="store_true", help="print every trial")
    opts = parser.parse_args()
    names = [n for n in SCENARIOS if not opts.only or opts.only in n]
    jobs = [
        (seed, SCENARIOS[n][0], opts.seconds, SCENARIOS[n][1], FaultSchedule(SCENARIOS[n][2]))
        for n in names for seed in range(opts.seeds)
    ]
    order = sorted(range(len(jobs)), key=lambda i: -jobs[i][1])  # longest first, for even load
    rows: list[dict[str, Any]] = [{} for _ in jobs]
    for i, row in zip(order, pmap(trial, [jobs[i] for i in order]), strict=True):
        rows[i] = row
    print(f"{opts.seeds} seeds of {opts.seconds:.0f} s each; totals over seeds")
    head = ("visits", "robot_collisions", "rack_collisions", "near_misses", "deadlocks",
            "retreats", "reroutes")
    print(f"{'scenario':24s}" + "".join(f"{h.replace('_', ' ')[:15]:>16s}" for h in head)
          + f"{'max standstill':>16s}")
    for k, name in enumerate(names):
        group = rows[k * opts.seeds:(k + 1) * opts.seeds]
        print(f"{name:24s}" + "".join(f"{sum(r[h] for r in group):16d}" for h in head)
              + f"{max(r['longest_standstill'] for r in group):16.1f}")
        if opts.rows:
            for row in group:
                print("   ", row)
