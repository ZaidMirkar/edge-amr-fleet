"""Writes documentation/04-results.md: every automated test and every simulation, from the data.

    ./check.sh                     # runs the tests; their results go to output/tests/
    python -m experiments.results  # then this

Nothing in that document is typed by hand. Results that exist only as a note are in evidence-log.md.
"""

from __future__ import annotations

import csv
import re
import statistics
import xml.etree.ElementTree as ET
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from backend.core.methods import LABELS
from experiments.evaluate import plan

RESULTS, OUT = Path("documentation/results"), Path("documentation/04-results.md")
JUNIT = Path("output/tests")
METHODS = ("P", "B0", "B1", "P-", "B0+")
AREAS = {
    "agent": ("Robot software", "localization, perception, shield, tracker, explanations"),
    "communication": ("Communication", "packets, stale messages, silent peers, radio model, UDP"),
    "coordination": ("Coordination", "whole robots meeting in the warehouse"),
    "core": ("Foundations", "settings, random numbers, clocks, geometry"),
    "distributed": ("Separate processes", "real processes and real network sockets"),
    "environment": ("Environment", "floor plan, zones, stations, all layout files"),
    "guides": ("Guides", "the examples printed in the documents"),
    "learning": ("Learning", "the learned policy cannot break safety"),
    "operator": ("Operator and dashboard", "emergency stop, zones, live controls, gateway"),
    "people": ("People", "walking around racks, obstacles and robots"),
    "planning": ("Planning", "A*, D* Lite and SIPP against slow but simple reference methods"),
    "right_of_way": ("Right-of-way", "claims, deadlocks, prediction, ORCA"),
    "system": ("Operating systems", "Windows, macOS, Linux: stopping programs, sockets, scripts"),
    "ros_convert": ("ROS 2 conversions", "with stand-in ROS modules; ROS 2 was not available"),
    "simulation": ("Simulator", "motion, collisions, battery, sensors, repeatability"),
    "tasks": ("Jobs and energy", "record merging, auction, charging, failures"),
}
Rows = list[dict[str, str]]


def read(path: Path) -> Rows:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def table(head: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def collect_tests() -> Rows:
    """Test results of the last ./check.sh, kept in documentation/results/tests.csv."""
    path = RESULTS / "tests.csv"
    rows: Rows = []
    for file in sorted(JUNIT.glob("test_*.xml")):
        for case in ET.parse(file).getroot().iter("testcase"):
            bad = [k for k in ("failure", "error", "skipped") if case.find(k) is not None]
            rows.append({"file": file.stem, "test": case.get("name", ""),
                         "result": bad[0] if bad else "passed",
                         "seconds": f"{float(case.get('time', 0)):.2f}"})
    if not rows:
        return read(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def tests(rows: Rows) -> list[str]:
    files: dict[str, Rows] = defaultdict(list)
    for r in rows:
        files[r["file"]].append(r)
    passed = sum(r["result"] == "passed" for r in rows)
    out = ["## 1. Automated tests", "",
           f"**{passed} of {len(rows)} tests passed** in the last recorded run of `./check.sh`. "
           "A test marked with a number of cases runs once for each set of inputs.", ""]
    summary = []
    for name, cases in files.items():
        title, covers = AREAS.get(name.removeprefix("test_"), (name, ""))
        good = sum(c["result"] == "passed" for c in cases)
        summary.append((title, covers, f"{good} / {len(cases)}",
                        f"{sum(float(c['seconds']) for c in cases):.0f}"))
    out += [table(("Area", "Covers", "Passed", "Seconds"), summary), "",
            "The time depends on how busy the computer is.", ""]
    for name, cases in files.items():
        title = AREAS.get(name.removeprefix("test_"), (name, ""))[0]
        out += [f"### {title}: `tests/{name}.py`", ""]
        groups: dict[str, Rows] = defaultdict(list)
        for c in cases:
            groups[c["test"].split("[")[0]].append(c)
        lines = []
        for test, group in groups.items():
            words = test.removeprefix("test_").replace("_", " ")
            count = f" ({len(group)} cases)" if len(group) > 1 else ""
            results = {c["result"] for c in group}
            lines.append((words[0].upper() + words[1:] + count, ", ".join(sorted(results))))
        out += [table(("What is checked", "Result"), lines), ""]
    return out


def number(value: str | None, digits: int = 0) -> str:
    return f"{float(value):.{digits}f}" if value not in (None, "") else "-"


def evaluation() -> list[str]:
    trials = read(RESULTS / "trials.csv")
    planned: dict[tuple[str, int], int] = defaultdict(int)
    for spec in plan():
        planned[spec.scenario, spec.robots] += 1
    done: dict[tuple[str, int], Rows] = defaultdict(list)
    for t in trials:
        done[t["scenario"], int(t["robots"])].append(t)
    hours = sum(float(t["makespan_s"]) * int(t["robots"]) for t in trials) / 3600
    contacts = sum(float(t["robot_collisions"]) + float(t["rack_collisions"]) for t in trials)
    out = ["## 2. Main evaluation", "",
           f"**{len(trials)} of {sum(planned.values())} planned trials are finished.** Together "
           f"they cover {hours:.0f} robot-hours of simulated driving with {contacts:.0f} contacts "
           "between robots or with racks, all methods included.", "",
           "A trial is one shift: a fleet delivers 6 jobs per robot. Every method gets the same "
           "map, starting places, jobs and random numbers.", "",
           table(("Short name", "Method"), [(m, LABELS[m]) for m in METHODS]), "",
           "### Progress", "",
           table(("Condition", "Robots", "Finished", "Planned"),
                 [(s, r, len(done.get((s, r), [])), n) for (s, r), n in planned.items()]), ""]
    summary = read(RESULTS / "summary.csv")
    compared = read(RESULTS / "comparisons.csv")
    started = {k: rows for k, rows in done.items() if rows}
    for (scenario, robots), rows in started.items():
        title = f"{scenario[0].upper() + scenario[1:]}, {robots} robots"
        lines = {r["method"]: r for r in summary
                 if (r["scenario"], r["robots"]) == (scenario, str(robots))}
        have = [m for m in METHODS if m in lines]
        if not have:
            continue
        out += [f"### {title}", ""]
        if len(rows) < planned[scenario, robots]:
            out += [f"**Preliminary:** {len(rows)} of {planned[scenario, robots]} trials.", ""]
        measures = (
            ("Trials", "trials", 0), ("Not finished within 1,200 s", "unfinished", 0),
            ("Total time, s", "makespan_s", 0), ("Mean time per job, s", "mean_completion_s", 0),
            ("Jobs per hour", "throughput_per_h", 0), ("Distance, m", "distance_m", 0),
            ("Energy, Wh", "energy_wh", 1), ("Utilization", "utilization", 2),
            ("Contacts between robots, all trials", "robot_collisions", 0),
            ("Contacts with racks, all trials", "rack_collisions", 0),
            ("Near misses, all trials", "near_misses", 0),
            ("Cells held by two robots, control steps in all trials", "double_holds", 0),
            ("Deadlocks per trial", "deadlocks", 1),
            ("Deadlock recovery, s", "deadlock_recovery_s", 2),
            ("Reroutes per trial", "reroutes", 1),
            ("Traffic per robot, kbit/s", "kbit_s_per_robot", 0))
        out += [table(("Measure (mean unless stated)", *have),
                      [(n, *(number(lines[m].get(k), d) for m in have)) for n, k, d in measures]),
                ""]
        pairs = [c for c in compared if (c["scenario"], c["robots"], c["metric"])
                 == (scenario, str(robots), "makespan_s")]
        if pairs:
            out += [table(("Method", "Against", "Pairs", "Time saved", "95% interval", "p", "Won"),
                          [(c["ours"], c["other"], c["pairs"], f"{c['less_percent']}%",
                            f"{c['ci_low']} to {c['ci_high']}%", c["wilcoxon_p"], c["ours_better"])
                           for c in pairs]), ""]
    out += ["### Every trial", "",
            "Total time in seconds. An asterisk marks a trial that did not finish.", ""]
    for (scenario, robots), rows in started.items():
        have = [m for m in METHODS if any(t["method"] == m for t in rows)]
        cells = {(t["seed"], t["method"]): number(t["makespan_s"])
                 + ("" if t["finished"] == "True" else " (*)") for t in rows}
        seeds = sorted({int(t["seed"]) for t in rows})
        body: list[tuple[Any, ...]] = [
            (s, *(cells.get((str(s), m), "-") for m in have)) for s in seeds]
        times = {m: [float(t["makespan_s"]) for t in rows if t["method"] == m] for m in have}
        body += [(name, *(f"{f(times[m]):.0f}" for m in have)) for name, f in
                 (("Median", statistics.median), ("Fastest", min), ("Slowest", max))]
        out += [f"**{scenario[0].upper() + scenario[1:]}, {robots} robots**", "",
                table(("Seed", *have), body), ""]
    return out


def studies() -> list[str]:
    out = ["## 3. Other simulations", ""]
    halls = read(RESULTS / "layouts.csv")
    if halls:
        out += ["### Layouts", "",
                "One run of the proposed method in each hall. It shows that the fleet works there, "
                "not that it is faster than another method. "
                f"Near misses in all runs together: {sum(int(h['near']) for h in halls)}.", "",
                table(("Layout", "Size, m", "Storage places", "Robots", "Jobs", "Time, s",
                       "Contacts", "Deadlocks"),
                      [(h["layout"], h["size"].replace("x", "×"), h["storage"], h["robots"],
                        h["jobs"], h["time_s"], h["contacts"], h["deadlocks"])
                       for h in halls]), ""]
    orca = read(RESULTS / "orca-study.csv")
    if orca:
        out += ["### ORCA alone", "",
                "Limit 60 s. Because of the last two cases, ORCA is not used in the project.", "",
                table(("Case", "Arrived", "Seconds"),
                      [(o["case"], f"{100 * float(o['share_arrived']):.0f}%",
                        number(o["seconds"], 1)) for o in orca]), ""]
    history = read(RESULTS / "learning-history.csv")
    if history:
        out += ["### Learned priorities", "",
                f"Training with 10 robots, {len(history)} of 5 generations. Each tries 12 sets of "
                "weights on three new seeds. The best of 12 always looks good by luck, so only the "
                "test on 20 unseen seeds counts.", "",
                table(("Generation", "Best saving, s", "Mean saving, s"),
                      [(h["generation"], h["best_saving_s"], h["mean_saving_s"]) for h in history]),
                ""]
        test = read(RESULTS / "learning-test.csv")
        if test:
            time = {(t["method"], t["seed"]): float(t["makespan_s"]) for t in test}
            saved = [time["P", s] - time["P+learned", s] for m, s in time if m == "P"]
            out += [f"**Test on {len(saved)} unseen seeds:** mean saving "
                    f"{statistics.mean(saved):.1f} s, standard deviation "
                    f"{statistics.stdev(saved):.1f} s, faster in {sum(x > 0 for x in saved)}.", ""]
        else:
            out += ["**The test has not run yet, so no benefit is claimed.**", ""]
    log = (RESULTS.parent / "evidence-log.md").read_text("utf-8")
    out += ["### Single measurements", "",
            "Stress runs, people, localization, planner speed, network and tuning, from the "
            "evidence log. The log also names the command for each.", ""]
    for part in re.split(r"\n## ", log)[1:]:
        found = re.findall(r"^\| (E[\d.]+) \| (.+?) \| .+ \|$", part, flags=re.M)
        if found:
            out += [f"**{part.splitlines()[0].split(' (')[0]}**", "",
                    table(("ID", "Result"), found), ""]
    return out


def main() -> None:
    for name in ("history", "test"):
        source = Path(f"output/learning/{name}.csv")
        if source.exists():
            (RESULTS / f"learning-{name}.csv").write_bytes(source.read_bytes())
    head = ["# Results of All Tests and Simulations", "",
            "<!-- Written by experiments/results.py. Do not edit. -->", "",
            "This document lists everything that was run: the automated tests, every trial of the "
            "main evaluation and the smaller studies. All results are from simulation. No physical "
            "robot was used.", ""]
    rows = collect_tests()
    text = "\n".join(head + tests(rows) + evaluation() + studies())
    OUT.write_text(text.rstrip() + "\n", encoding="utf-8")
    print(f"{len(rows)} tests, {len(read(RESULTS / 'trials.csv'))} trials written to {OUT}")


if __name__ == "__main__":
    main()
