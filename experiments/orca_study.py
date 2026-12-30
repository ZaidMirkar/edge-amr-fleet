"""Where ORCA works and where it does not: an open floor against a narrow aisle.

Point robots that can move in any direction, so this flatters ORCA compared with real wheels.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

from backend.collision_avoidance.orca import Neighbour, orca_velocity

RADIUS, SPEED, DT = 0.35, 1.5, 0.05


def simulate(start: np.ndarray, goal: np.ndarray, walls: list[tuple[float, float]] | None,
             limit: float = 60.0) -> tuple[float, float, float]:
    """Returns (share arrived, time until all arrived or the limit, smallest gap)."""
    pos, vel = start.copy(), np.zeros_like(start)
    gap, t = math.inf, 0.0
    while t < limit and np.hypot(*(goal - pos).T).max() > 0.15:
        new = np.zeros_like(vel)
        for i in range(len(pos)):
            to_goal = goal[i] - pos[i]
            dist = math.hypot(*to_goal) or 1.0
            speed = min(SPEED, dist / 0.5)
            around = [Neighbour(tuple(pos[j]), tuple(vel[j]), RADIUS)
                      for j in range(len(pos)) if j != i]
            for low, high in walls or []:  # walls as a dense row of fixed discs on each side
                for x in np.arange(pos[i][0] - 1.5, pos[i][0] + 1.6, 0.25):
                    around += [Neighbour((x, low - 0.1), (0, 0), 0.1),
                               Neighbour((x, high + 0.1), (0, 0), 0.1)]
            new[i] = orca_velocity(tuple(pos[i]), tuple(vel[i]), tuple(to_goal / dist * speed),
                                   RADIUS, SPEED, around, tau=2.0, dt=DT)
        vel = new
        pos = pos + vel * DT
        t += DT
        if len(pos) > 1:
            d = np.hypot(*(pos[:, None] - pos[None]).transpose(2, 0, 1))
            gap = min(gap, float((d + 10 * np.eye(len(pos))).min()) - 2 * RADIUS)
    arrived = float(np.mean(np.hypot(*(goal - pos).T) <= 0.15))
    return arrived, t, gap


if __name__ == "__main__":
    rows = []
    rng = np.random.default_rng(0)
    for n in (2, 4, 8, 12):
        angle = np.arange(n) * 2 * np.pi / n
        circle = 6.0 * np.column_stack((np.cos(angle), np.sin(angle)))
        start = circle + rng.normal(0, 0.02, circle.shape)
        rows.append((f"open floor, {n} robots swap sides", *simulate(start, -circle, None)))
    head_on = np.array([[0.0, 0.5], [10.0, 0.51]])
    rows.append(("1 m aisle, 2 robots head-on",
                 *simulate(head_on, head_on[::-1].copy(), [(0.0, 1.0)])))
    path = Path("documentation/results/orca-study.csv")
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("case", "share_arrived", "seconds", "smallest_gap_m"))
        writer.writerows(rows)
    for case, arrived, t, gap in rows:
        print(f"{case:36s} arrived {arrived:4.0%}  after {t:5.1f} s  smallest gap {gap:+.3f} m")
