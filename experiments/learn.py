"""Policy search for the optional learned module (cross-entropy method).

    python -m experiments.learn train    # writes output/learning/history.csv and weights.json
    python -m experiments.learn test     # learned against classical on unseen seeds

Three separate sets of seeds: training 201 to 299, choice of the final weights 301 to 306, test 401
to 420. Neither the tuning seeds (from 101) nor the evaluation seeds (1 to 30) are used.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path
from typing import Any

import numpy as np

from experiments.parallel import pmap
from experiments.trial import Spec, run_trial

OUT = Path("output/learning")
NAMES = ("rank_queue", "rank_nearby", "rank_remaining", "switch_base", "switch_nearby",
         "crowd_base", "crowd_nearby")
SPREAD = np.array([3.0, 1.5, 3.0, 0.7, 0.2, 0.7, 0.2])  # initial standard deviations
ROBOTS, JOBS, LIMIT = 10, 40, 900.0
POPULATION, ELITE, GENERATIONS, SEEDS_EACH = 12, 4, 5, 3
WORKERS: int | None = None


def settings(weights: np.ndarray) -> dict[str, Any]:
    values = dict(zip(NAMES, map(float, weights), strict=True))
    return {"learning": {"enabled": True, **values}}


def cost(row: dict[str, Any]) -> float:
    """What the search minimizes. Any contact makes a candidate useless."""
    hits = row["robot_collisions"] + row["rack_collisions"]
    return row["makespan_s"] + 1000.0 * hits + 500.0 * (not row["finished"])


def scores(candidates: list[np.ndarray], seeds: range) -> list[float]:
    """Mean saving in seconds against the classical method on the same seeds."""
    specs = [Spec("P", ROBOTS, JOBS, s, limit=LIMIT) for s in seeds]
    specs += [Spec("P", ROBOTS, JOBS, s, overrides=settings(c), limit=LIMIT)
              for c in candidates for s in seeds]
    costs = [cost(r) for r in pmap(run_trial, specs, WORKERS)]
    n = len(seeds)
    base = costs[:n]
    return [statistics.mean(b - c for b, c in zip(base, costs[n * (i + 1):n * (i + 2)],
                                                  strict=True)) for i in range(len(candidates))]


def train() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    mean, spread = np.zeros(len(NAMES)), SPREAD.copy()
    finalists = [mean]
    with (OUT / "history.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["generation", "best_saving_s", "mean_saving_s", *NAMES])
        for g in range(GENERATIONS):
            batch = [mean + spread * rng.standard_normal(len(mean)) for _ in range(POPULATION)]
            seeds = range(201 + g * SEEDS_EACH, 201 + (g + 1) * SEEDS_EACH)  # new ones every time
            gains = scores(batch, seeds)
            order = np.argsort(gains)[::-1][:ELITE]
            elite = np.array([batch[i] for i in order])
            mean, spread = elite.mean(axis=0), elite.std(axis=0) + 0.1 * SPREAD
            finalists.append(mean)
            writer.writerow([g + 1, round(max(gains), 1), round(statistics.mean(gains), 1),
                             *np.round(mean, 4)])
            handle.flush()
            print(f"generation {g + 1}: best saving {max(gains):.1f} s, "
                  f"mean {statistics.mean(gains):.1f} s", flush=True)
    chosen = finalists[1:]
    gains = scores(chosen, range(301, 307))
    best = int(np.argmax(gains))
    print("savings of each generation's mean on the selection seeds:", np.round(gains, 1))
    result = {"weights": dict(zip(NAMES, np.round(chosen[best], 4).tolist(), strict=True)),
              "generation": best + 1, "selection_saving_s": round(gains[best], 2)}
    (OUT / "weights.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def test() -> None:
    weights = json.loads((OUT / "weights.json").read_text("utf-8"))["weights"]
    learned = {"learning": {"enabled": True, **weights}}
    seeds = range(401, 421)
    specs = [Spec("P", ROBOTS, 60, s, overrides=o, limit=1200.0)
             for o in ({}, learned) for s in seeds]
    rows = pmap(run_trial, specs, WORKERS)
    for i, row in enumerate(rows):
        row["method"] = "P" if i < len(seeds) else "P+learned"
    with (OUT / "test.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    saved = [a["makespan_s"] - b["makespan_s"]
             for a, b in zip(rows[:len(seeds)], rows[len(seeds):], strict=True)]
    print(f"mean saving {statistics.mean(saved):.1f} s over {len(saved)} seeds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("train", "test"))
    parser.add_argument("--workers", type=int)
    opts = parser.parse_args()
    WORKERS = opts.workers
    {"train": train, "test": test}[opts.step]()
