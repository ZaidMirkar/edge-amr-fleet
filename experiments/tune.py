"""Compares settings of the proposed method on tuning seeds (101 and up).

The evaluation in ``evaluate.py`` uses seeds 1 to 30 only, so it never sees a workload that was used
to choose a setting.
"""

from __future__ import annotations

import argparse
import statistics
from typing import Any

from experiments.parallel import pmap
from experiments.trial import Spec, run_trial

VARIANTS: dict[str, dict[str, Any]] = {
    "as configured": {},
    "lookahead 4": {"coordination": {"lookahead": 4}},
    "switch_gain 1": {"coordination": {"switch_gain": 1.0}},
    "wrong_way .1": {"planning": {"wrong_way_penalty": 0.1}},
    "crowding_seconds 6": {"tasks": {"crowding_seconds": 6.0}},
    "old bays": {"coordination": {"clear_bay_exits": False}},
    "no crowding": {"coordination": {"congestion": False}},
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robots", type=int, default=10)
    parser.add_argument("--seeds", type=int, default=6)
    parser.add_argument("--only", nargs="*", default=list(VARIANTS))
    parser.add_argument("--baseline", action="store_true", help="also run B0")
    opts = parser.parse_args()
    cases = [("P", n, VARIANTS[n]) for n in opts.only] + ([("B0", "B0", {})] * opts.baseline)
    seeds = range(101, 101 + opts.seeds)
    specs = [Spec(m, opts.robots, 6 * opts.robots, s, overrides=o) for m, _, o in cases
             for s in seeds]
    rows = pmap(run_trial, specs)
    for i, case in enumerate(cases):
        group = rows[i * opts.seeds:(i + 1) * opts.seeds]
        spans = [r["makespan_s"] for r in group]
        print(f"{case[1]:18s} makespan {statistics.mean(spans):6.1f}  mean completion "
              f"{statistics.mean(r['mean_completion_s'] for r in group):6.1f}  distance "
              f"{statistics.mean(r['distance_m'] for r in group):6.0f}  late "
              f"{sum(r['late'] for r in group):3d}  reroutes {sum(r['reroutes'] for r in group):3d}"
              f"  deadlocks {sum(r['deadlocks'] for r in group):2d}  collisions "
              f"{sum(r['robot_collisions'] + r['rack_collisions'] for r in group)}  double holds "
              f"{sum(r['double_holds'] for r in group)}  near "
              f"{sum(r['near_misses'] for r in group)}  {spans}", flush=True)
