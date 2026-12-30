"""Task records, auction rule, energy estimates, and whole fleets doing jobs."""

import itertools

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.agents.mission import Mission, Phase
from backend.battery_management.energy import EnergyModel
from backend.core.config import load_config
from backend.core.types import Cell
from backend.environment.layout import StationKind, WarehouseLayout
from backend.planning.costs import CostModel, LaneRules
from backend.planning.fields import time_field
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.fleet import Fleet
from backend.simulation.workload import make_tasks
from backend.task_allocation.auction import Offer, nearest_idle, pick_task
from backend.task_allocation.tasks import Status, Task, TaskBook, merge, pack, unpack

A, B = Cell(1, 1), Cell(5, 5)
records = st.builds(
    Task, st.just("T"), st.just(A), st.just(B), st.just(5.0), st.just(0.0), st.just(9.0),
    st.sampled_from(Status), st.integers(0, 3), st.sampled_from(["", "R1", "R2", "R3"]),
    st.sampled_from([0.0, 10.0, 20.0]),
)


@given(st.lists(records, min_size=1, max_size=5), st.randoms())
def test_merging_gives_the_same_record_in_any_order(versions, random):
    def fold(items):
        out = items[0]
        for item in items[1:]:
            out = merge(out, item)
        return out
    shuffled = [*versions, *versions]  # repeated messages must not matter either
    random.shuffle(shuffled)
    assert fold(shuffled).precedence() == fold(versions).precedence()


def test_precedence_rules():
    def task(status, epoch=0, owner="", bid=0.0):
        return Task("T", A, B, 5, 0, 9, status, epoch, owner, bid)
    ordered = [
        task(Status.OPEN), task(Status.ASSIGNED, 0, "R2", 20), task(Status.ASSIGNED, 0, "R3", 10),
        task(Status.ASSIGNED, 0, "R1", 10), task(Status.OPEN, 1),
        task(Status.ASSIGNED, 1, "R9", 99), task(Status.CARRIED, 0, "R2"),
        task(Status.STRANDED), task(Status.DONE),
    ]
    for weak, strong in itertools.combinations(ordered, 2):
        assert merge(weak, strong) == merge(strong, weak) == strong


def test_records_survive_packing_and_keep_their_local_times():
    task = Task("T1", A, B, 7.5, 100.0, 250.0, Status.ASSIGNED, 2, "R1", 33.25)
    other = unpack(pack(task, 110.0), 4.0)  # the receiver's clock is 106 s behind
    assert (other.released, other.deadline) == (-6.0, 144.0)
    book = TaskBook()
    assert book.put(task, 110.0)
    assert not book.put_row(pack(task, 110.0), 111.0)
    assert book.put_row(pack(Task("T1", A, B, 7.5, 0, 0, Status.DONE), 50.0), 112.0)
    assert book.tasks["T1"].released == 100.0 and book.tasks["T1"].status is Status.DONE


def test_every_record_is_repeated_eventually():
    book = TaskBook()
    for i in range(70):
        book.put(Task(f"T{i}", A, B, 5, 0, 9), 0.0)
    sent = set()
    for k in range(10):
        batch = book.batch(100.0 + k, "R1")
        assert len(batch) <= 16 and len({t.id for t in batch}) == len(batch)
        sent |= {t.id for t in batch}
    assert len(sent) == 70


@settings(max_examples=60)
@given(st.integers(0, 10**6))
def test_no_two_robots_claim_the_same_task_when_bids_are_known(seed):
    rng = np.random.default_rng(seed)
    tasks = [Task(f"T{i}", A, B, 5, 0, 9) for i in range(6)]
    bids = {f"R{r}": {t.id: float(rng.integers(1, 6)) for t in tasks if rng.random() < 0.7}
            for r in range(4)}
    taken = []
    for robot, own in bids.items():
        offers = [Offer(t, own[t.id], float(rng.random())) for t in tasks if t.id in own]
        rivals = {r: b for r, b in bids.items() if r != robot}
        got = pick_task(offers, rivals, robot)
        if got is not None:
            taken.append(got.task.id)
    assert len(taken) == len(set(taken))
    assert taken  # the lowest bid of all always wins something


def test_nearest_idle_gives_each_robot_a_different_task():
    where = {"R1": 0, "R2": 10, "R3": 12}
    tasks = [Task("T1", Cell(11, 0), B, 5, 0, 9), Task("T2", Cell(12, 0), B, 5, 2, 9)]
    got = {r: nearest_idle(tasks, list(where), lambda q, t: abs(where[q] - t.pickup.x), r)
           for r in where}
    assert {r: t and t.id for r, t in got.items()} == {"R1": None, "R2": "T1", "R3": "T2"}


def test_travel_time_field_matches_forward_search(cfg):
    from backend.planning.astar import astar
    layout = WarehouseLayout(cfg.warehouse)
    model = CostModel(layout, cfg.planning, LaneRules(layout))
    rng = np.random.default_rng(0)
    cells = [c for c in layout.storage_cells]
    for _ in range(15):
        a, b = (cells[i] for i in rng.integers(len(cells), size=2))
        heading = int(rng.integers(4))
        found = astar(model, a, b, heading)
        expected = time_field(cfg.warehouse, cfg.planning, b).time(a, heading)
        assert expected == pytest.approx(found[1])


# -- fleets ------------------------------------------------------------------------------------

def deliver(robots, count, overrides=None, faults=(), seconds=400, soc=1.0, seed=3, tasks=None):
    cfg = load_config(overrides={**(overrides or {}), "seed": seed})
    fleet = Fleet(cfg, FaultSchedule(faults))
    layout = fleet.world.layout
    for i, station in enumerate(layout.stations_of(StationKind.PARKING)[:robots]):
        fleet.add_robot(f"R{i + 1:02d}", station.cell, soc=soc)
    fleet.add_tasks(tasks(layout) if tasks else make_tasks(layout, seed, count))
    while fleet.world.time < seconds and not (fleet.world.time > 1 and fleet.all_done):
        fleet.tick()
    kinds = [e.kind for e in fleet.world.events]
    assert not [k for k in kinds if "collision" in k]
    dropped = [e.subjects[1] for e in fleet.world.events if e.kind == "item_dropped"]
    assert len(dropped) == len(set(dropped))  # nothing delivered twice
    return fleet


def rules(fleet):
    return {d.rule for a in fleet.agents.values() for d in a.log.recent}


@pytest.mark.parametrize("overrides", [
    {}, {"tasks": {"auction": False}}, {"network": {"loss": 0.3}},
], ids=["auction", "nearest", "30% loss"])
def test_all_jobs_are_delivered_once(overrides):
    fleet = deliver(4, 8, overrides)
    assert len(fleet.completed) == 8
    fleet.run(6)
    for agent in fleet.agents.values():  # and everybody knows it
        assert all(t.status is Status.DONE for t in agent.mission.book.tasks.values())


def test_jobs_are_delivered_during_a_partition():
    halves = {"groups": [["R01", "R02"], ["R03", "R04"]]}
    fleet = deliver(4, 8, faults=[Fault(6.0, "partition", halves), Fault(60.0, "heal")])
    assert len(fleet.completed) == 8


def far_jobs(layout):
    docks = [s.cell for s in layout.stations_of(StationKind.DROP)]
    return [Task(f"T{i}", c, docks[i], 10.0, 0.0, 200.0)
            for i, c in enumerate((Cell(4, 20), Cell(7, 20), Cell(10, 20)))]


def test_job_of_a_failed_robot_is_taken_over():
    fleet = deliver(3, 3, faults=[Fault(6.0, "fail_robot", {"robot_id": "R02"})], tasks=far_jobs)
    assert len(fleet.completed) == 3
    assert "task_reopened" in rules(fleet)


def test_load_on_a_failed_robot_is_reported_as_stranded_not_as_done():
    cfg = load_config(overrides={"seed": 3})
    fleet = Fleet(cfg)
    for i, station in enumerate(fleet.world.layout.stations_of(StationKind.PARKING)[:3]):
        fleet.add_robot(f"R0{i + 1}", station.cell)
    fleet.add_tasks(far_jobs(fleet.world.layout))
    while not any(e.kind == "item_picked" for e in fleet.world.events):
        fleet.tick()
        assert fleet.world.time < 100
    event = next(e for e in fleet.world.events if e.kind == "item_picked")
    robot, item = event.subjects[:2]
    fleet.run(2)
    fleet.world.fail_robot(robot)
    fleet.run(100)
    others = [a for r, a in fleet.agents.items() if r != robot]
    assert all(a.mission.book.tasks[item].status is Status.STRANDED for a in others)
    assert len(fleet.completed) == 2 and item not in fleet.completed
    # After a restart the robot finds the load on board and finishes the job.
    fleet.world.recover_robot(robot)
    fleet.run(90)
    assert item in fleet.completed
    assert "resumed" in {d.rule for d in fleet.agents[robot].log.recent}


# -- battery -----------------------------------------------------------------------------------

def test_energy_estimate_is_on_the_safe_side(cfg):
    fleet = Fleet(cfg)
    agent = fleet.add_robot("R01", Cell(4, 1))
    goal, body = Cell(28, 22), fleet.world.robots["R01"]
    agent.visit([goal])
    fleet.run(1.5)
    before = body.soc
    while not agent.visited and fleet.world.time < 90:
        fleet.tick()
    used = (before - body.soc) * cfg.battery.capacity_wh
    estimate = EnergyModel(cfg).trip(time_field(cfg.warehouse, cfg.planning, goal).time(Cell(4, 1)),
                                     0.0)
    assert agent.visited
    assert used <= estimate <= 1.6 * used


def test_low_batteries_are_charged_and_the_jobs_still_get_done():
    fleet = deliver(6, 8, soc=0.2, seconds=420)  # six robots, four chargers
    assert len(fleet.completed) == 8
    assert {"charge_low", "charge_done"} <= rules(fleet)
    assert "load_missing" not in rules(fleet)  # taking a job at the charger once caused this
    assert min(r.soc for r in fleet.world.robots.values()) > 0.03


def test_no_robot_runs_empty_in_a_long_shift():
    fleet = deliver(3, 30, soc=0.5, seconds=900)
    assert len(fleet.completed) == 30
    assert min(r.soc for r in fleet.world.robots.values()) > 0.03


def test_a_quick_restart_does_not_lose_the_job():
    """The others see the robot again before they would take its job, so it must offer it itself."""
    faults = FaultSchedule([Fault(6.0, "fail_robot", {"robot_id": "R02"}),
                            Fault(9.0, "recover_robot", {"robot_id": "R02"})])
    fleet = Fleet(load_config(overrides={"seed": 3}), faults)
    for i in (1, 2, 3):
        fleet.add_robot(f"R0{i}", fleet.world.layout.stations[f"PK{i}"].cell)
    docks = [s.cell for s in fleet.world.layout.stations_of(StationKind.DROP)]
    pickups = (Cell(4, 20), Cell(7, 20), Cell(10, 20))
    fleet.add_tasks([Task(f"T{i}", c, docks[i], 10.0, 0.0, 200.0) for i, c in enumerate(pickups)])
    while fleet.world.time < 200 and not (fleet.world.time > 10 and fleet.all_done):
        fleet.tick()
    assert sorted(fleet.completed) == ["T0", "T1", "T2"]


def test_a_loaded_robot_takes_no_job_before_it_knows_its_own():
    mission = Mission.__new__(Mission)
    mission.phase, mission.current, mission._loaded = Phase.IDLE, None, True
    assert not mission._available()
    mission._loaded = False
    assert mission._available()
