"""Static PNG of the warehouse and recorded paths. Needs the ``analysis`` extra."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

from backend.environment.layout import StationKind, ZoneKind  # noqa: E402
from backend.simulation.trace import Trace  # noqa: E402
from backend.simulation.world import World  # noqa: E402

INK, MUTED, RACK, BAY = "#191919", "#666666", "#d6d6d6", "#efefef"
SERIES = ("#257de0", "#f47230", "#00b894")  # validated for up to three series on one map


def render(world: World, path: Path, trace: Trace | None = None, title: str = "") -> None:
    layout, size = world.layout, world.layout.cell_size
    fig, ax = plt.subplots(figsize=(13, 8.6), dpi=130)
    for x in range(layout.width):
        for y in range(layout.height):
            if layout.blocked[x, y]:
                ax.add_patch(Rectangle((x * size, y * size), size, size, color=RACK, lw=0))
    for cell in world.blocked_cells:
        ax.add_patch(Rectangle(
            (cell.x * size, cell.y * size), size, size, fc="white", ec=INK, hatch="xxx", lw=0.8
        ))
    for station in layout.stations.values():
        cx, cy = layout.centre(station.cell)
        half = size / 2
        ax.add_patch(Rectangle((cx - half, cy - half), size, size, fc=BAY, ec="#b5b5b5", lw=0.6))
        if station.kind is not StationKind.PARKING:
            ax.text(cx, cy, station.id, ha="center", va="center", fontsize=6.5, color=INK)
    for zone in layout.zones.values():
        if zone.kind is ZoneKind.AISLE:
            top = max(zone.cells, key=lambda c: c.y)
            cx, cy = layout.centre(top)
            ax.text(cx, cy, zone.id, ha="center", va="center", fontsize=6.5, color=MUTED)
    if len(world.robots) > len(SERIES) and trace is not None:
        raise ValueError(f"at most {len(SERIES)} robots can be told apart by colour on one map")
    for i, robot in enumerate(world.robots.values()):
        colour = SERIES[i] if trace is not None else SERIES[0]
        if trace is not None and (points := trace.path_of(robot.id)):
            ax.plot(*zip(*points, strict=True), color=colour, lw=2, label=robot.id, zorder=3)
        ax.add_patch(Circle(
            robot.pose[:2], world.cfg.robot.radius, fc=colour, ec="white", lw=1.5, zorder=4
        ))
        ax.annotate(
            robot.id, robot.pose[:2], xytext=(9, 7), textcoords="offset points",
            fontsize=8, color=INK, zorder=5,
            bbox={"fc": "white", "ec": "none", "pad": 1, "alpha": 0.85},
        )
    if trace is not None and len(world.robots) > 1:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.05), ncol=3, frameon=False)
    ax.set(
        xlim=(0, layout.width * size), ylim=(0, layout.height * size), aspect="equal",
        xlabel="x (m)", ylabel="y (m)",
    )
    ax.tick_params(colors=MUTED, length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=INK)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
