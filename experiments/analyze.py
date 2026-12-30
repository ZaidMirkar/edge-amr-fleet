"""Statistics and charts from ``output/evaluation/trials.csv``.

    python -m experiments.analyze

Writes ``documentation/results/``: a copy of the raw trials, summary.csv, comparisons.csv, tables.md
and the charts. Everything there can be regenerated with this one command.

Rules, fixed before the results were complete: trials are compared in pairs with the same seed. A
trial that did not finish counts with the time limit, which understates how bad it was, and the
number of such trials is always shown. Collisions are reported as counts with an upper bound.
"""

from __future__ import annotations

import csv
import shutil
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

SOURCE, OUT = Path("output/evaluation/trials.csv"), Path("documentation/results")
LEARNING = Path("output/learning")
METRICS = (
    "makespan_s", "mean_completion_s", "throughput_per_h", "distance_m", "robot_collisions",
    "near_misses", "deadlocks", "deadlock_recovery_s", "kbit_s_per_robot", "packet_loss",
    "energy_wh", "utilization", "reroutes", "late",
)
METHODS = ("P", "P-", "B0+", "B0", "B1")
NAMES = {"P": "Proposed", "P-": "Negotiation only", "B0+": "Auction only",
         "B0": "Stop-and-wait", "B1": "Central planner"}
INK, MUTED, GRID = "#1f2328", "#656d76", "#e3e6ea"
COLOURS = {"P": "#257de0", "B0": "#f47230", "B1": "#00b894"}
Key = tuple[str, int, str]
Rows = dict[Key, dict[int, dict[str, Any]]]


def number(text: str) -> Any:
    if text in ("True", "False"):
        return text == "True"
    try:
        return float(text)
    except ValueError:
        return text or None


def load(path: Path) -> Rows:
    out: Rows = defaultdict(dict)
    with path.open(encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            row = {k: v if k in ("scenario", "method") else number(v) for k, v in raw.items()}
            out[row["scenario"], int(row["robots"]), row["method"]][int(row["seed"])] = row
    return out


def interval(values: np.ndarray, samples: int = 10_000) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean."""
    rng = np.random.default_rng(0)
    means = values[rng.integers(0, len(values), (samples, len(values)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def compare(rows: Rows, scenario: str, robots: int, ours: str, other: str,
            metric: str = "makespan_s") -> dict[str, Any] | None:
    a, b = rows.get((scenario, robots, ours), {}), rows.get((scenario, robots, other), {})
    seeds = sorted(a.keys() & b.keys())
    if len(seeds) < 5:
        return None
    x = np.array([a[s][metric] for s in seeds], float)
    y = np.array([b[s][metric] for s in seeds], float)
    percent = 100 * (y - x) / y
    low, high = interval(percent)
    p = float(wilcoxon(x, y).pvalue) if np.any(x != y) else 1.0
    return {
        "scenario": scenario, "robots": robots, "ours": ours, "other": other, "metric": metric,
        "pairs": len(seeds), "ours_mean": round(x.mean(), 1), "other_mean": round(y.mean(), 1),
        "less_percent": round(float(percent.mean()), 1), "ci_low": round(low, 1),
        "ci_high": round(high, 1), "wilcoxon_p": float(f"{p:.2g}"),
        "ours_better": int((x < y).sum()),
        "ours_unfinished": sum(not a[s]["finished"] for s in seeds),
        "other_unfinished": sum(not b[s]["finished"] for s in seeds),
    }


def summary(rows: Rows) -> list[dict[str, Any]]:
    out = []
    for (scenario, robots, method), trials in rows.items():
        line: dict[str, Any] = {
            "scenario": scenario, "robots": robots, "method": method, "trials": len(trials),
            "unfinished": sum(not t["finished"] for t in trials.values()),
            "rack_collisions": int(sum(t["rack_collisions"] for t in trials.values())),
            "double_holds": int(sum(t["double_holds"] for t in trials.values())),
        }
        for metric in METRICS:
            values = [t[metric] for t in trials.values() if t[metric] is not None]
            if metric in ("robot_collisions", "near_misses"):
                line[metric] = int(sum(values))  # totals, since they are rare
                continue
            line[metric] = round(statistics.mean(values), 3) if values else None
            line[f"{metric}_sd"] = round(statistics.stdev(values), 3) if len(values) > 1 else None
        out.append(line)
    return out


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def table(rows: list[dict[str, Any]], columns: dict[str, str]) -> str:
    lines = ["| " + " | ".join(columns.values()) + " |", "|" + "---|" * len(columns)]
    for r in rows:
        lines.append("| " + " | ".join("–" if r[c] is None else str(r[c]) for c in columns) + " |")
    return "\n".join(lines) + "\n"


# -- charts ----------------------------------------------------------------------------------------

def style(ax: Any, title: str, axis: str = "x") -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=12)
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, labelsize=9)


def save(fig: Any, name: str) -> None:
    fig.savefig(OUT / f"{name}.png", dpi=200, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")  # for LaTeX
    plt.close(fig)


def forest(items: list[dict[str, Any]], labels: list[str], title: str, name: str) -> None:
    """Mean saving with its interval, one line per comparison."""
    fig, ax = plt.subplots(figsize=(7.2, 0.42 * len(items) + 1.3))
    y = np.arange(len(items))[::-1]
    for r, k in zip(items, y, strict=True):
        ax.plot([r["ci_low"], r["ci_high"]], [k, k], color=COLOURS["P"], linewidth=2)
        ax.plot(r["less_percent"], k, "o", color=COLOURS["P"], markersize=8,
                markeredgecolor="white", markeredgewidth=1.5)
        ax.annotate(f"{r['less_percent']:.1f}%", (max(r["ci_high"], r["less_percent"]), k),
                    xytext=(8, 0), textcoords="offset points", va="center", fontsize=9, color=INK,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5}, zorder=5)
    ax.axvline(0, color=MUTED, linewidth=1)
    ax.axvline(20, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
    ax.annotate("20% target", (20, 1.0), xycoords=("data", "axes fraction"), xytext=(4, 0),
                textcoords="offset points", fontsize=8, color=MUTED)
    ax.set_yticks(y, labels)
    ax.set_ylim(-0.6, len(items) - 0.4)
    ax.margins(x=0.12)
    ax.set_xlabel("Less total completion time than the other method, % (95% interval)", fontsize=9,
                  color=MUTED)
    style(ax, title)
    save(fig, name)


def by_method(rows: Rows, robots: int, metric: str, label: str, title: str, name: str) -> None:
    """Every trial as a dot and the mean as a line, one row per method."""
    methods = [m for m in METHODS if ("nominal", robots, m) in rows]
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    rng = np.random.default_rng(0)
    for k, m in enumerate(reversed(methods)):
        values = np.array([t[metric] or 0 for t in rows["nominal", robots, m].values()], float)
        ax.plot(values, k + rng.uniform(-0.16, 0.16, len(values)), "o", markersize=5, alpha=0.45,
                color=COLOURS["P"], markeredgewidth=0)
        ax.plot([values.mean()] * 2, [k - 0.3, k + 0.3], color=INK, linewidth=2)
        ax.annotate(f"{values.mean():.0f}", (values.mean(), k + 0.32), ha="center", va="bottom",
                    fontsize=9, color=INK)
    ax.set_yticks(range(len(methods)), [NAMES[m] for m in reversed(methods)])
    ax.set_ylim(-0.6, len(methods) - 0.3)
    ax.set_xlabel(label, fontsize=9, color=MUTED)
    style(ax, title)
    save(fig, name)


def by_fleet(rows: Rows) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    sizes = sorted({r for s, r, _ in rows if s == "nominal"})
    for m in ("P", "B0", "B1"):
        points = [(n, [t["throughput_per_h"] for t in rows["nominal", n, m].values()])
                  for n in sizes if ("nominal", n, m) in rows]
        x, means = [p[0] for p in points], [statistics.mean(p[1]) for p in points]
        ax.plot(x, means, "-o", color=COLOURS[m], linewidth=2, markersize=8,
                markeredgecolor="white", markeredgewidth=1.5, label=NAMES[m])
    ax.set_xticks(sizes)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Robots", fontsize=9, color=MUTED)
    ax.set_ylabel("Jobs per hour", fontsize=9, color=MUTED)
    style(ax, "Throughput by fleet size (mean over seeds)", "y")
    ax.legend(frameon=False, fontsize=9, labelcolor=INK, loc="upper left")
    save(fig, "throughput")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if SOURCE.exists():  # otherwise, as in a new copy of the project, use the published trials
        shutil.copy(SOURCE, OUT / "trials.csv")
        if (code := SOURCE.with_name("code.sha256")).exists():
            shutil.copy(code, OUT / "code.sha256")
        else:  # the old fingerprint does not belong to these trials
            (OUT / "code.sha256").unlink(missing_ok=True)
    # Read the copy: a running evaluation may add trials to the source at any moment.
    rows = load(OUT / "trials.csv")
    lines = summary(rows)
    write(OUT / "summary.csv", lines)

    sizes = sorted({r for s, r, _ in rows if s == "nominal"})
    others = list(dict.fromkeys(s for s, _, _ in rows if s not in ("nominal",
                                                                   "coordinator failure")))
    compared = [c for m in ("makespan_s", "mean_completion_s", "distance_m", "energy_wh")
                for s, n in [("nominal", n) for n in sizes] + [(s, 10) for s in others]
                for pair in (("P", "B0"), ("P", "B1"), ("P", "P-"), ("P", "B0+"), ("P-", "B0"),
                             ("B0+", "B0"))
                if (c := compare(rows, s, n, *pair, metric=m))]
    write(OUT / "comparisons.csv", compared)
    main_ones = [c for c in compared if c["metric"] == "makespan_s"]
    against = [c for c in main_ones if (c["ours"], c["other"]) == ("P", "B0")]
    nominal = [c for c in against if c["scenario"] == "nominal"]
    disturbed = [c for c in against if c["scenario"] != "nominal"]
    forest(nominal, [f"{c['robots']} robots" for c in nominal],
           "Proposed against stop-and-wait, by fleet size", "saving-by-fleet")
    if disturbed:
        forest(disturbed, [c["scenario"].capitalize() for c in disturbed],
               "Proposed against stop-and-wait under disturbance, 10 robots",
               "saving-under-disturbance")
    parts = [c for c in main_ones if c["scenario"] == "nominal" and c["robots"] == 10]
    forest(parts, [f"{NAMES[c['ours']]} vs {NAMES[c['other']].lower()}" for c in parts],
           "Where the gain comes from, 10 robots", "ablation")
    by_method(rows, 10, "makespan_s", "Total completion time, s",
              "60 jobs with 10 robots, one dot per seed", "makespan-10")
    by_fleet(rows)

    ours = [t for (_, _, m), trials in rows.items() if m == "P" for t in trials.values()]
    hours = sum(t["makespan_s"] * t["robots"] for t in ours) / 3600
    hits = int(sum(t["robot_collisions"] for t in ours))
    text = ["# Result tables", "", "Generated by `python -m experiments.analyze`. Simulation only.",
            "", "## Total completion time", "",
            table(main_ones, {
                "scenario": "Scenario", "robots": "Robots", "ours": "Method", "other": "Against",
                "pairs": "Pairs", "ours_mean": "Method, s", "other_mean": "Other, s",
                "less_percent": "Less time, %", "ci_low": "95% from", "ci_high": "to",
                "wilcoxon_p": "p", "ours_better": "Wins", "ours_unfinished": "Unfinished",
                "other_unfinished": "Other unfinished"}),
            "## All metrics (means; collisions and near misses are totals)", "",
            table(lines, {
                "scenario": "Scenario", "robots": "Robots", "method": "Method", "trials": "Trials",
                "unfinished": "Unfinished", "makespan_s": "Total, s",
                "mean_completion_s": "Mean per job, s", "throughput_per_h": "Jobs/h",
                "distance_m": "Distance, m", "energy_wh": "Energy, Wh",
                "utilization": "Utilization", "robot_collisions": "Robot collisions",
                "rack_collisions": "Rack collisions", "near_misses": "Near misses",
                "double_holds": "Double holds", "deadlocks": "Deadlocks",
                "deadlock_recovery_s": "Recovery, s", "reroutes": "Reroutes",
                "kbit_s_per_robot": "kbit/s per robot", "packet_loss": "Packet loss"}),
            "## Safety of the proposed method", "",
            f"{hits} robot collisions in {len(ours)} trials and {hours:.0f} robot-hours."
            + (f" With none observed, the 95% upper bound is {3 / hours:.3f} per robot-hour "
               "(rule of three), under the simulator's assumptions." if hits == 0 else ""), ""]
    (OUT / "tables.md").write_text("\n".join(text), encoding="utf-8")
    if (LEARNING / "test.csv").exists():
        for name in ("history.csv", "weights.json", "test.csv"):
            shutil.copy(LEARNING / name, OUT / f"learning-{name}")
        found = load(LEARNING / "test.csv")
        for metric in ("makespan_s", "mean_completion_s"):
            print("learned policy:", compare(found, "nominal", 10, "P+learned", "P", metric))
    print((OUT / "tables.md").read_text("utf-8"))


if __name__ == "__main__":
    main()
