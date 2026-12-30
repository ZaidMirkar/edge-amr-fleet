"""Position error of the onboard filter against ground truth, over many seeds."""

from __future__ import annotations

import math
import sys

import numpy as np

from backend.core.config import load_config
from backend.core.types import Cell
from backend.simulation.demo import RouteFollower, full_route
from backend.simulation.fleet import Fleet
from experiments.parallel import pmap


def errors_for(seed: int) -> tuple[list[float], int]:
    cfg = load_config(overrides={"seed": seed})
    fleet = Fleet(cfg, make_agent=RouteFollower)
    world = fleet.world
    stops = [Cell(1, 23), Cell(7, 16), Cell(20, 11), Cell(34, 6), Cell(37, 0)]
    agent = fleet.add_robot("R01", stops[0])
    agent.tracker.set_path(full_route(world.layout, stops))
    errors = []
    while not agent.tracker.done and world.time < 200:
        truth = world.robots["R01"].pose
        fleet.tick()
        errors.append(math.dist(truth[:2], agent.pose[:2]))
    if not agent.tracker.done:
        raise RuntimeError(f"seed {seed}: route not finished")
    return errors, world.count("rack_collision")


if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    results = pmap(errors_for, range(seeds))
    pooled = np.concatenate([r[0] for r in results])
    print(f"seeds {seeds}, samples {len(pooled)}, rack collisions {sum(r[1] for r in results)}")
    print(f"RMS {np.sqrt(np.mean(pooled**2)):.4f} m, 95th percentile "
          f"{np.percentile(pooled, 95):.4f} m, max {pooled.max():.4f} m")
