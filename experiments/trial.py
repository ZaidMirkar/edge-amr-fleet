"""One experiment trial: a fleet, a batch of jobs, and everything we measure about it."""

from __future__ import annotations

import collections
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from backend.agents.mission import Phase
from backend.communication.peers import Link
from backend.core.config import load_config
from backend.core.methods import METHODS, combine
from backend.core.rng import stream
from backend.environment.layout import StationKind
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.fleet import Fleet
from backend.simulation.workload import make_tasks

BUSY = set(Phase) - {Phase.IDLE, Phase.TO_PARKING, Phase.TO_CHARGER, Phase.CHARGING}


@dataclass(frozen=True)
class Spec:
    """Two specs that differ only in ``method`` see the same map, starts, jobs and faults."""

    method: str
    robots: int
    tasks: int
    seed: int
    scenario: str = "nominal"
    overrides: Mapping[str, Any] = field(default_factory=dict)
    faults: Iterable[Fault] = ()
    soc: float = 1.0
    limit: float = 1800.0


def build(spec: Spec) -> Fleet:
    settings = combine(METHODS[spec.method], spec.overrides, {"seed": spec.seed})
    fleet = Fleet(load_config(overrides=settings), FaultSchedule(spec.faults))
    layout = fleet.world.layout
    parking = layout.stations_of(StationKind.PARKING)
    places = stream(spec.seed, "starts").permutation(len(parking))[:spec.robots]
    for i, k in enumerate(sorted(places)):
        fleet.add_robot(f"R{i + 1:02d}", parking[k].cell, soc=spec.soc)
    fleet.add_tasks(make_tasks(layout, spec.seed, spec.tasks))
    return fleet


def double_holds(fleet: Fleet) -> int:
    """Cells that two robots in contact with each other both believe to own right now. Must be 0."""
    owner: dict[str, str] = {}
    count = 0
    for robot_id, agent in fleet.agents.items():
        if fleet.world.robots[robot_id].failed:
            continue
        for resource, claim in agent.nav.book.claims.items():
            if not claim.held or "," not in resource:
                continue  # an aisle may have several holders with the same direction
            other = owner.setdefault(resource, robot_id)
            if other != robot_id:
                views = agent.views.get(other), fleet.agents[other].views.get(robot_id)
                count += all(v is not None and v.link is not Link.LOST for v in views)
    return count


def settled(fleet: Fleet) -> bool:
    """Every job is delivered, or its load is on a robot that broke down and stays that way."""
    if not fleet.source.empty:
        return False
    stuck = {r.item for r in fleet.world.robots.values() if r.failed}
    return all(t in fleet.completed or t in stuck for t in fleet.announced)


def run_trial(spec: Spec) -> dict[str, Any]:
    fleet = build(spec)
    world = fleet.world
    busy = alive = double = 0
    while world.time < spec.limit and not (world.time > 1 and settled(fleet)):
        fleet.tick()
        double += double_holds(fleet)
        for robot_id, agent in fleet.agents.items():
            if not world.robots[robot_id].failed:
                alive += 1
                busy += agent.mission.phase in BUSY
    kinds = collections.Counter(e.kind for e in world.events)
    navs = [a.nav for a in fleet.agents.values()]
    done = [t - fleet.announced[k].released for k, t in fleet.completed.items()]
    late = sum(t > fleet.announced[k].deadline for k, t in fleet.completed.items())
    deadlocks = sum(n.deadlocks for n in navs)
    network = fleet.network
    return {
        "scenario": spec.scenario, "robots": spec.robots, "method": spec.method,
        "seed": spec.seed, "tasks": spec.tasks, "completed": len(done),
        "finished": settled(fleet), "makespan_s": round(world.time, 2),
        "mean_completion_s": round(sum(done) / len(done), 2) if done else None,
        "late": late,
        "throughput_per_h": round(3600 * len(done) / world.time, 2),
        "distance_m": round(sum(r.distance for r in world.robots.values()), 1),
        "energy_wh": round(sum(r.energy_wh for r in world.robots.values()), 2),
        "utilization": round(busy / max(1, alive), 4),
        "robot_collisions": kinds["robot_collision"], "rack_collisions": kinds["rack_collision"],
        "double_holds": double, "near_misses": kinds["near_miss"], "deadlocks": deadlocks,
        "deadlock_recovery_s": round(sum(n.deadlock_time for n in navs) / deadlocks, 2)
        if deadlocks else None,
        "retreats": sum(n.retreats for n in navs), "reroutes": sum(n.reroutes for n in navs),
        "kbit_s_per_robot": round(8e-3 * network.sent_bytes / world.time / spec.robots, 2),
        "packet_loss": round(network.lost_packets / max(1, network.sent_packets), 4),
        "robot_failures": kinds["robot_failed"],
    }
