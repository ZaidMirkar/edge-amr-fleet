"""Random operator actions, as from the dashboard, to look for unsafe situations.

    python -m experiments.operator_stress --seeds 12

Breakdowns, repairs, people, blocked cells, restricted zones, dead zones, packet loss, split
networks and emergency stops at random times. The main evaluation covers few of these. A person
walks without looking, so a contact with a *stopped* robot is the person's doing and listed
separately.
"""

from __future__ import annotations

import argparse
import collections
from typing import Any

from backend.core.rng import stream
from backend.core.types import Cell
from backend.simulation.faults import Fault, apply_fault
from experiments.parallel import pmap
from experiments.trial import Spec, build

ACTIONS = ("fail", "fail", "repair", "repair", "block", "clear", "person", "person gone", "zone",
           "no zone", "dead zone", "loss", "split", "heal", "stop")


def run(args: tuple[int, int, float]) -> dict[str, Any]:
    seed, robots, seconds = args
    rng = stream(seed, "operator")
    fleet = build(Spec("P", robots, 200, seed))
    world, net = fleet.world, fleet.network
    lanes = [Cell(x, y) for x in range(world.layout.width) for y in range(world.layout.height)
             if world.layout.is_free(Cell(x, y)) and world.layout.station_at(Cell(x, y)) is None]
    zones: dict[str, list[Cell]] = {}
    notes: list[str] = []
    seen, next_action, release = 0, 15.0, 0.0

    def fault(action: str, **values: Any) -> None:
        apply_fault(Fault(world.time, action, values), world, net)

    def act(action: str) -> None:
        nonlocal release
        cell = lanes[int(rng.integers(len(lanes)))]
        names = sorted(world.robots)
        broken = [r for r in names if world.robots[r].failed]
        if action == "fail" and len(broken) < 2:
            fault("fail_robot", robot_id=names[int(rng.integers(len(names)))])
        elif action == "repair" and broken:
            fault("recover_robot", robot_id=broken[0])
        elif action == "block" and len(world.blocked_cells) < 4:
            fault("block_cells", cells=[cell])
        elif action == "clear":
            world.unblock_cells(world.blocked_cells)
        elif action == "person" and not world.obstacles:
            row = int(rng.choice([1, 2, 11, 12, 21, 22]))
            x = int(rng.integers(3, 28))
            fault("spawn_obstacle", id="P1", waypoints=[(x + 0.5, row + 0.5), (x + 8.5, row + 0.5)],
                  speed=0.6)
        elif action == "person gone" and world.obstacles:
            world.remove_obstacle("P1")
        elif action in ("zone", "no zone"):
            zones.clear()
            if action == "zone":
                zones["Z1"] = [c for c in lanes if c.x == cell.x and abs(c.y - cell.y) < 3]
            fleet.set_rules(zones=zones)
        elif action == "dead zone":
            fault("add_dead_zone", name="D", x0=cell.x, y0=cell.y, x1=cell.x + 6, y1=cell.y + 6)
        elif action == "loss":
            fault("set_loss", loss=float(rng.choice([0.01, 0.3])), burst_length=3.0)
        elif action == "split":
            fault("partition", groups=[names[::2], names[1::2]])
        elif action == "heal":
            fault("heal")
        elif action == "stop":
            fleet.set_rules(stop=True, zones=zones)
            release = world.time + 4

    while world.time < seconds:
        if world.time >= next_action:
            action = ACTIONS[int(rng.integers(len(ACTIONS)))]
            next_action = world.time + float(rng.uniform(3, 12))
            try:
                act(action)
            except ValueError:
                pass  # for example something stands on the cell to be blocked
        if release and world.time > release:
            fleet.set_rules(zones=zones)
            release = 0.0
        speeds = {r.id: r.v for r in world.robots.values()}
        fleet.tick()
        for event in world.events[seen:]:
            if "collision" in event.kind:
                still = event.kind == "obstacle_collision" and all(
                    speeds.get(s, 0) < 0.02 for s in event.subjects)
                kind = "person walked into a standing robot" if still else event.kind
                notes.append(kind)
                robot = world.robots[event.subjects[0]] if event.subjects[0] in world.robots \
                    else world.robots[event.subjects[1]]
                print(f"seed {seed}, {event.time:.1f} s: {kind} {event.subjects} at "
                      f"({robot.pose.x:.2f}, {robot.pose.y:.2f})", flush=True)
        seen = len(world.events)
    return {"seed": seed, "delivered": len(fleet.completed), **collections.Counter(notes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--first", type=int, default=501)
    parser.add_argument("--robots", type=int, default=6)
    parser.add_argument("--seconds", type=float, default=300.0)
    parser.add_argument("--workers", type=int)
    opts = parser.parse_args()
    jobs = [(s, opts.robots, opts.seconds) for s in range(opts.first, opts.first + opts.seeds)]
    for row in pmap(run, jobs, opts.workers):
        print(row)
