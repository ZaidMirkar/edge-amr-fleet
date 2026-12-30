"""How fast could the fleet be if robots never got in each other's way?

Plays through the jobs with the robots' own travel-time model, but without any traffic. A robot
alone on the floor needs about 4 s more per trip than that model says (start, first turn), so that
is added.
The gap between this and a measured run is what traffic costs. It is an estimate, not a strict lower
bound, because a cleverer allocation could be faster still.
"""

from __future__ import annotations

import argparse
import statistics

from backend.core.config import load_config
from backend.core.types import Cell
from backend.planning.fields import time_field
from experiments.trial import Spec, build

START_COST = 4.0  # seconds, measured with a single robot


def ideal_makespan(robots: int, tasks: int, seed: int, auction: bool) -> float:
    cfg = load_config()
    fleet = build(Spec("P", robots, tasks, seed))
    fleet.source.step(0.0)
    jobs = sorted(fleet.announced.values(), key=lambda t: t.id)
    layout = fleet.world.layout

    def travel(a: Cell, b: Cell) -> float:
        return time_field(cfg.warehouse, cfg.planning, b).time(a) + START_COST

    free = [(0.0, i, layout.cell_at(*r.pose[:2]))
            for i, r in enumerate(fleet.world.robots.values())]
    while jobs:
        now, i, place = min(free)
        if auction:  # the job with the shortest empty trip
            job = min(jobs, key=lambda t: (travel(place, t.pickup), t.id))
        else:        # the oldest job
            job = jobs[0]
        jobs.remove(job)
        done = (now + travel(place, job.pickup) + travel(job.pickup, job.drop)
                + 2 * cfg.tasks.service_time)
        free[[f[1] for f in free].index(i)] = (done, i, job.drop)
    return max(t for t, _, _ in free)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs=2, default=(101, 106))
    opts = parser.parse_args()
    seeds = range(opts.seeds[0], opts.seeds[1] + 1)
    print("robots  auction, no traffic  oldest job first, no traffic")
    for robots in (3, 5, 10, 20):
        values = [statistics.mean(ideal_makespan(robots, 6 * robots, s, a) for s in seeds)
                  for a in (True, False)]
        print(f"{robots:6d}  {values[0]:17.0f} s  {values[1]:25.0f} s")
