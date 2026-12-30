"""Fits the planners' travel-time model to measured drives of single robots."""

from __future__ import annotations

import itertools

import numpy as np

from backend.core.config import load_config
from backend.core.types import Cell
from backend.planning.astar import astar
from backend.planning.costs import CostModel, LaneRules, direction
from backend.simulation.demo import RouteFollower
from backend.simulation.fleet import Fleet
from experiments.parallel import pmap


def drive(seed: int) -> tuple[int, int, float]:
    """Cells, corners and measured seconds for one random route."""
    cfg = load_config(overrides={"seed": seed})
    fleet, rng = Fleet(cfg, make_agent=RouteFollower), np.random.default_rng(seed)
    layout = fleet.world.layout
    cells = [Cell(x, y) for x in range(layout.width) for y in range(layout.height)
             if layout.is_free(Cell(x, y))]
    a, b = (cells[i] for i in rng.choice(len(cells), 2, replace=False))
    model = CostModel(layout, cfg.planning, LaneRules(layout))
    found = astar(model, a, b)
    assert found is not None
    path = found[0]
    headings = [direction(p, q) for p, q in itertools.pairwise(path)]
    agent = fleet.add_robot("R01", a, headings[0] * np.pi / 2)
    agent.tracker.set_path(path)
    while not agent.tracker.done:
        fleet.tick()
        if fleet.world.time > 300:
            raise RuntimeError(f"seed {seed} did not finish")
    corners = sum(p != q for p, q in itertools.pairwise(headings))
    return len(headings), corners, fleet.world.time


if __name__ == "__main__":
    rows = np.array(pmap(drive, range(200)))
    design = np.column_stack((rows[:, 0], rows[:, 1], np.ones(len(rows))))
    fit, *_ = np.linalg.lstsq(design, rows[:, 2], rcond=None)
    error = rows[:, 2] - design @ fit
    print(f"measured: {fit[0]:.3f} s per cell, {fit[1]:.3f} s per corner, {fit[2]:.3f} s fixed")
    print(f"fit error RMS {error.std():.3f} s over {len(rows)} drives")
    plan = load_config().planning
    model = rows[:, 0] * plan.cell_time + rows[:, 1] * plan.turn_time
    ratio = rows[:, 2] / np.maximum(model, 0.1)
    print(f"actual / planned time with current config: median {np.median(ratio):.3f}")
