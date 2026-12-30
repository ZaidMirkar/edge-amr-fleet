"""Writes the numbers and tables that the LaTeX documents include.

    python -m experiments.latex      # after python -m experiments.analyze

No result is typed by hand in ``paper.tex`` or ``report.tex``. Each one is a macro or table from
here, so new trials only need this command and a new build.
"""

from __future__ import annotations

import csv
import re
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from experiments.analyze import NAMES, interval, load, summary
from experiments.evaluate import plan

RESULTS, OUT = Path("documentation/results"), Path("documentation/latex/generated")
WORDS = {"P": "P", "P-": "N", "B0+": "A", "B0": "S", "B1": "C"}  # macro names allow letters only
ORDER = ("P", "P-", "B0+", "B0", "B1")
SIZE = 10  # fleet size that the running text refers to


def read(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def minus(text: str) -> str:
    """A real minus sign instead of a hyphen before numbers."""
    return re.sub(r"(?<![\w}-])-(?=\d)", "$-$", text)


def tex(text: Any) -> str:
    return minus(str(text).replace("%", r"\%").replace("_", r"\_"))


def p_value(text: str) -> str:
    value = float(text)
    return r"$<$0.001" if value < 0.001 else f"{value:.3f}"


def table(spec: str, head: list[str], rows: list[list[Any]]) -> str:
    lines = [rf"\begin{{tabular}}{{{spec}}}", r"\toprule", " & ".join(head) + r" \\", r"\midrule"]
    lines += [" & ".join(tex(c) for c in row) + r" \\" for row in rows]
    return "\n".join([*lines, r"\bottomrule", r"\end{tabular}"]) + "\n"


def learning() -> str:
    """The learned policy against the classical one, or that this is still open."""
    path = RESULTS / "learning-test.csv"
    if not path.exists():
        return ("Training of this policy had not finished when this version was built. No result "
                "is reported and no benefit is claimed.")
    groups = load(path)
    pair = [next(g for (_, _, m), g in groups.items() if m == name) for name in ("P", "P+learned")]
    a, b = ([g[s]["makespan_s"] for s in sorted(pair[0])] for g in pair)
    percent = 100 * (np.array(a) - np.array(b)) / np.array(a)
    low, high = interval(percent)
    verdict = "faster" if low > 0 else "slower" if high < 0 else "not measurably different"
    return (rf"On {len(a)} unseen seeds the learned policy was {verdict}: "
            rf"{percent.mean():.1f}\% less "
            rf"time (95\% interval {low:.1f} to {high:.1f}\%).")


def label(scenario: str, robots: Any) -> str:
    return f"{robots} robots" if scenario == "nominal" else scenario.capitalize()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    trials, compared = load(RESULTS / "trials.csv"), read("comparisons.csv")
    lines = {(r["scenario"], r["robots"], r["method"]): r for r in summary(trials)}
    macros: dict[str, str] = {}

    done = Counter((s, n) for (s, n, _), group in trials.items() for _ in group)
    planned = Counter((s.scenario, s.robots) for s in plan())
    total = sum(planned.values())
    macros["TrialsDone"], macros["TrialsPlanned"] = str(sum(done.values())), str(total)
    complete = sum(done.values()) >= total
    macros["DataStatus"] = "Final data" if complete else (
        rf"Preliminary data: {sum(done.values())} of {total} planned trials")
    missing = [label(*k) for k in planned if not done[k]]
    partial = [f"{label(*k)} ({done[k]} of {planned[k]} trials)" for k in planned
               if 0 < done[k] < planned[k]]
    macros["Pending"] = "All planned conditions are complete." if complete else (
        (f"Still running: {tex(', '.join(partial))}. " if partial else "")
        + (f"Not started: {tex(', '.join(missing))}." if missing else ""))

    for metric, short in (("makespan_s", "Total"), ("mean_completion_s", "Mean"),
                          ("distance_m", "Distance"), ("energy_wh", "Energy")):
        for c in compared:
            if (c["scenario"], c["robots"], c["metric"]) != ("nominal", str(SIZE), metric):
                continue
            name = f"{short}{WORDS[c['ours']]}vs{WORDS[c['other']]}"
            macros[name] = rf"{c['less_percent']}\%"
            macros[name + "CI"] = rf"{c['ci_low']} to {c['ci_high']}\%"
            macros[name + "p"] = p_value(c["wilcoxon_p"])
            macros[name + "Pairs"], macros[name + "Wins"] = c["pairs"], c["ours_better"]
    for m in ORDER:
        row = lines.get(("nominal", SIZE, m))
        if row:
            times = [t["makespan_s"] for t in trials["nominal", SIZE, m].values()]
            row["median"], row["slowest"] = statistics.median(times), max(times)
            macros[f"Makespan{WORDS[m]}"] = f"{row['makespan_s']:.0f}"
            macros[f"Median{WORDS[m]}"] = f"{row['median']:.0f}"
            macros[f"Slowest{WORDS[m]}"] = f"{row['slowest']:.0f}"
            macros[f"Rate{WORDS[m]}"] = f"{row['kbit_s_per_robot']:.0f}"
            macros[f"Deadlocks{WORDS[m]}"] = f"{row['deadlocks']:.1f}"
            macros[f"Unfinished{WORDS[m]}"] = str(row["unfinished"])
    goal = next((c for c in compared if (c["scenario"], c["robots"], c["ours"], c["other"],
                 c["metric"]) == ("nominal", str(SIZE), "P", "B0", "makespan_s")), None)
    if goal:
        low, high = float(goal["ci_low"]), float(goal["ci_high"])
        macros["TargetVerdict"] = (
            "was met" if low >= 20 else "was missed" if high < 20
            else "was neither met nor ruled out")
    macros["LearningText"] = learning()
    everything = [t for group in trials.values() for t in group.values()]
    ours = [t for (_, _, m), group in trials.items() if m == "P" for t in group.values()]
    hours = sum(t["makespan_s"] * t["robots"] for t in ours) / 3600
    hits = sum(t["robot_collisions"] + t["rack_collisions"] for t in ours)
    macros["AllContacts"] = str(int(sum(
        t["robot_collisions"] + t["rack_collisions"] for t in everything)))
    macros["OurContacts"], macros["OurTrials"] = str(int(hits)), str(len(ours))
    macros["OurHours"] = f"{hours:.0f}"
    macros["ContactBound"] = f"{3 / hours:.2f}" if hits == 0 else "--"
    macros["OurNear"] = str(int(sum(t["near_misses"] for t in ours)))
    macros["DoubleHolds"] = str(int(sum(t["double_holds"] for t in everything)))
    (OUT / "numbers.tex").write_text("% Generated by experiments/latex.py.\n" + "".join(
        rf"\newcommand{{\{k}}}{{{minus(v)}}}" + "\n" for k, v in macros.items()), encoding="utf-8")

    order = {k: i for i, k in enumerate(planned)}
    main_ones = sorted((c for c in compared if c["metric"] == "makespan_s"),
                       key=lambda c: order[c["scenario"], int(c["robots"])])
    (OUT / "comparisons.tex").write_text(table(
        "llrrrrr", ["Method", "Against", "Pairs", "Saving", "95\\% interval", "$p$", "Wins"],
        [[NAMES[c["ours"]], NAMES[c["other"]], c["pairs"], f"{c['less_percent']}%",
          f"{c['ci_low']} to {c['ci_high']}%", p_value(c["wilcoxon_p"]), c["ours_better"]]
         for c in main_ones if (c["scenario"], c["robots"]) == ("nominal", str(SIZE))]),
        encoding="utf-8")
    (OUT / "conditions.tex").write_text(table(
        "lrrrrrr", ["Condition", "Pairs", "Proposed (s)", "Stop-and-wait (s)", "Saving",
                    "95\\% interval", "Not finished"],
        [[label(c["scenario"], c["robots"]), c["pairs"], c["ours_mean"], c["other_mean"],
          f"{c['less_percent']}%", f"{c['ci_low']} to {c['ci_high']}%",
          f"{c['ours_unfinished']} / {c['other_unfinished']}"]
         for c in main_ones if (c["ours"], c["other"]) == ("P", "B0")]), encoding="utf-8")
    (OUT / "sizes.tex").write_text(table(
        "rlrrrr", ["Robots", "Against", "Saving", "95\\% interval", "$p$", "Wins"],
        [[c["robots"], NAMES[c["other"]], f"{c['less_percent']}%",
          f"{c['ci_low']} to {c['ci_high']}%", p_value(c["wilcoxon_p"]),
          f"{c['ours_better']}/{c['pairs']}"]
         for other in ("B0", "B1")
         for c in sorted(main_ones, key=lambda c: int(c["robots"]))
         if (c["scenario"], c["ours"], c["other"]) == ("nominal", "P", other)]), encoding="utf-8")
    halls = read("layouts.csv")
    (OUT / "layouts.tex").write_text(table(
        "lrrrrrr", ["Layout", "Size (m)", "Robots", "Jobs done", "Time (s)", "Contacts",
                    "Deadlocks"],
        [[h["layout"], h["size"].replace(" x ", r"$\times$"), h["robots"], h["jobs"],
          h["time_s"], h["contacts"], h["deadlocks"]] for h in halls]), encoding="utf-8")
    rows = []
    for title, key, digits in (
        ("Trials", "trials", 0), ("Total completion time (s)", "makespan_s", 0),
        ("\\quad median (s)", "median", 0), ("\\quad slowest trial (s)", "slowest", 0),
        ("Mean time per job (s)", "mean_completion_s", 0),
        ("Throughput (jobs/h)", "throughput_per_h", 0), ("Distance (m)", "distance_m", 0),
        ("Energy (Wh)", "energy_wh", 1), ("Utilization", "utilization", 2),
        ("Robot contacts (total)", "robot_collisions", 0),
        ("Rack contacts (total)", "rack_collisions", 0),
        ("Near misses (total)", "near_misses", 0), ("Deadlocks per trial", "deadlocks", 1),
        ("Deadlock recovery (s)", "deadlock_recovery_s", 2),
        ("Reroutes per trial", "reroutes", 0),
        ("Traffic per robot (kbit/s)", "kbit_s_per_robot", 0),
    ):
        cells = []
        for m in ORDER:
            value = lines.get(("nominal", SIZE, m), {}).get(key)
            cells.append("--" if value is None else f"{value:.{digits}f}")
        rows.append([title, *cells])
    (OUT / "metrics.tex").write_text(table("l" + "r" * len(ORDER), ["Metric", *(
        NAMES[m] for m in ORDER)], rows), encoding="utf-8")
    print(macros["DataStatus"], "|", macros["Pending"])


if __name__ == "__main__":
    main()
