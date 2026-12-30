"""The main evaluation: every method on identical maps, starts, jobs, faults and seeds.

    python -m experiments.evaluate            # runs whatever is still missing
    python -m experiments.evaluate --list     # shows the plan and what is done
    python -m experiments.evaluate --only partition --out output/evaluation/partition-fixed.csv

Each finished trial is appended to ``output/evaluation/trials.csv`` at once, so the run can be
stopped and continued. Seeds 1 to 30 are used only here; settings were chosen on seeds from 101.
"""

from __future__ import annotations

import argparse
import csv
import time
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from backend.core.rng import stream
from backend.core.types import Cell
from backend.simulation.central import NAME as CENTRAL
from backend.simulation.faults import Fault
from experiments.trial import Spec, run_trial

RESULTS = Path("output/evaluation/trials.csv")
LIMIT = 1200.0  # simulated seconds; a run that needs longer counts as not finished
JOBS_PER_ROBOT = 6


def scenario(name: str, seed: int) -> dict[str, Any]:
    """Disturbance settings. They depend on the seed only, never on the method."""
    if name == "blocked aisles":
        rng = stream(seed, "blocked")
        columns = [4 + 3 * int(i) for i in rng.choice(11, 2, replace=False)]
        cells = [Cell(x, y) for x, y in zip(columns, (7, 16), strict=True)]
        return {"faults": (Fault(40.0, "block_cells", {"cells": cells}),)}
    if name.startswith("loss"):
        return {"overrides": {"network": {"loss": int(name.split()[1][:-1]) / 100}}}
    if name == "partition":
        halves = [[f"R{i:02d}" for i in range(1, 11, 2)], [f"R{i:02d}" for i in range(2, 11, 2)]]
        return {"faults": (Fault(60.0, "partition", {"groups": halves}), Fault(120.0, "heal"))}
    if name == "robot failure":
        victim = f"R{int(stream(seed, 'victim').integers(1, 11)):02d}"
        return {"faults": (Fault(60.0, "fail_robot", {"robot_id": victim}),)}
    if name == "low battery":
        return {"soc": 0.3}
    if name == "coordinator failure":  # the network treats it like any other node
        return {"faults": (Fault(60.0, "radio_off", {"robot_id": CENTRAL}),)}
    return {}


def plan() -> Iterator[Spec]:
    """Most important first, so that an interrupted run is still useful."""
    def specs(name: str, methods: tuple[str, ...], robots: int, seeds: int) -> Iterator[Spec]:
        for seed in range(1, seeds + 1):
            for method in methods:
                yield Spec(method, robots, JOBS_PER_ROBOT * robots, seed, name, limit=LIMIT,
                           **scenario(name, seed))

    every = ("P", "B0", "B1", "P-", "B0+")
    for robots in (10, 5, 3):
        yield from specs("nominal", every, robots, 30)
    for name in ("blocked aisles", "loss 10%", "loss 30%", "loss 50%", "partition",
                 "robot failure", "low battery"):
        yield from specs(name, ("P", "B0"), 10, 10)
    yield from specs("coordinator failure", ("B1",), 10, 10)
    yield from specs("nominal", ("P", "B0", "B1"), 20, 8)


def key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return str(row["scenario"]), str(row["robots"]), str(row["method"]), str(row["seed"])


def finished(results: Path = RESULTS) -> set[tuple[str, str, str, str]]:
    if not results.exists():
        return set()
    with results.open(encoding="utf-8") as handle:
        return {key(row) for row in csv.DictReader(handle)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--only", help="run one condition, for example: partition")
    parser.add_argument("--out", type=Path, default=RESULTS, help="another file for the trials")
    opts = parser.parse_args()
    done = finished(opts.out)
    todo = [s for s in plan() if key(vars(s)) not in done and opts.only in (None, s.scenario)]
    print(f"{len(done)} trials done, {len(todo)} to do", flush=True)
    if opts.list or not todo:
        return
    opts.out.parent.mkdir(parents=True, exist_ok=True)
    begin = time.time()
    with (ProcessPoolExecutor(opts.workers) as pool,
          opts.out.open("a", newline="", encoding="utf-8") as handle):
        writer: csv.DictWriter[str] | None = None
        jobs = {pool.submit(run_trial, s): s for s in todo}
        failed = 0
        for i, future in enumerate(as_completed(jobs), 1):
            if error := future.exception():  # never lose the other trials because of one
                failed += 1
                print(f"FAILED {key(vars(jobs[future]))}: {error!r}", flush=True)
                continue
            row = future.result()
            if writer is None:
                writer = csv.DictWriter(handle, list(row))
                if not done:
                    writer.writeheader()
            writer.writerow(row)
            handle.flush()
            if i % 20 == 0:
                left = (time.time() - begin) / i * (len(todo) - i) / 60
                print(f"{i} of {len(todo)}, about {left:.0f} min left", flush=True)
    if failed:
        raise SystemExit(f"{failed} trials failed and are missing from the results")


if __name__ == "__main__":
    main()
