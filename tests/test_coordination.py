"""Whole robots meeting each other in the simulated warehouse."""

import math

import pytest

from backend.core.config import load_config
from backend.core.types import Cell, Pose
from backend.environment.obstacles import MovingObstacle
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.fleet import Fleet
from experiments.stress import STOP_AND_WAIT

NORTH, SOUTH, EAST, WEST = math.pi / 2, -math.pi / 2, 0.0, math.pi


def meet(cfg, starts, faults=(), seconds=60, before=None):
    """starts: robot -> (start cell, heading, goals). Runs until everybody has arrived."""
    fleet = Fleet(cfg, FaultSchedule(faults))
    for robot, (cell, heading, goals) in starts.items():
        fleet.add_robot(robot, Cell(*cell), heading).visit([Cell(*g) for g in goals])
    if before:
        before(fleet)
    while fleet.world.time < seconds:
        fleet.tick()
        if all(a.visited >= len(starts[r][2]) for r, a in fleet.agents.items()):
            break
    return fleet


def clean(fleet):
    return not [e for e in fleet.world.events if "collision" in e.kind or e.kind == "near_miss"]


def rules(fleet, robot=None):
    agents = [fleet.agents[robot]] if robot else fleet.agents.values()
    return [d.rule for a in agents for d in a.log.recent]


@pytest.mark.parametrize("overrides", [{}, STOP_AND_WAIT], ids=["proposed", "stop-and-wait"])
def test_head_on_through_the_same_aisle(overrides):
    fleet = meet(load_config(overrides=overrides), {
        "R01": ((4, 1), NORTH, [(4, 12)]), "R02": ((4, 12), SOUTH, [(4, 1)]),
    })
    assert all(a.visited == 1 for a in fleet.agents.values()) and clean(fleet)
    assert fleet.world.time < 40


def test_crossing_at_an_intersection(cfg):
    fleet = meet(cfg, {
        "R01": ((8, 11), EAST, [(20, 11)]), "R02": ((13, 6), NORTH, [(13, 17)]),
        "R03": ((18, 12), WEST, [(6, 12)]),
    })
    assert all(a.visited == 1 for a in fleet.agents.values()) and clean(fleet)
    assert fleet.world.time < 25  # nobody had to wait long


def test_blocked_aisle_causes_a_reroute_and_peers_are_told(cfg):
    fleet = meet(cfg, {
        "R01": ((13, 1), NORTH, [(13, 12)]), "R02": ((14, 1), WEST, []),
    }, [Fault(0.0, "block_cells", {"cells": [Cell(13, 8)]})])
    assert fleet.agents["R01"].visited == 1 and clean(fleet)
    text = [d.text for d in fleet.agents["R01"].log.recent if d.rule == "reroute_blocked"]
    assert text == ["R01 rerouted because cell (13, 8) in A4 is blocked."]
    assert Cell(13, 8) in fleet.agents["R02"].nav.hazards


def test_reopened_aisle_is_used_again(cfg):
    fleet = meet(cfg, {"R01": ((13, 1), NORTH, [(13, 12), (13, 1)])}, [
        Fault(0.0, "block_cells", {"cells": [Cell(13, 8)]}),
        Fault(12.0, "unblock_cells", {"cells": [Cell(13, 8)]}),
    ], seconds=90)
    assert fleet.agents["R01"].visited == 2 and clean(fleet)
    assert not fleet.agents["R01"].nav.hazards


def test_circular_wait_is_detected_and_resolved():
    """Two robots inside facing aisles, each wanting the other's aisle, cannot both continue."""
    cfg = load_config(overrides={"coordination": {"time_aware": False, "stall_timeout": 50.0}})
    fleet = meet(cfg, {
        "R01": ((13, 9), NORTH, [(13, 16)]), "R02": ((13, 14), SOUTH, [(13, 6)]),
    }, seconds=60)
    assert all(a.visited == 1 for a in fleet.agents.values()) and clean(fleet)
    assert "deadlock" in rules(fleet) and "retreat" in rules(fleet)


def test_time_aware_planning_avoids_the_same_deadlock(cfg):
    fleet = meet(cfg, {
        "R01": ((13, 9), NORTH, [(13, 16)]), "R02": ((13, 14), SOUTH, [(13, 6)]),
    })
    assert all(a.visited == 1 for a in fleet.agents.values()) and clean(fleet)


def test_robot_exits_a_bay_while_another_waits_for_it(cfg):
    fleet = meet(cfg, {
        "R01": ((15, 0), NORTH, [(16, 8)]), "R02": ((20, 1), WEST, [(15, 0)]),
        "R03": ((10, 1), EAST, [(15, 0), (12, 2)]),
    }, seconds=90)
    assert fleet.agents["R01"].visited == 1 and clean(fleet)


def test_head_on_without_any_communication(cfg):
    fleet = meet(cfg, {
        "R01": ((4, 1), NORTH, [(4, 12)]), "R02": ((4, 12), SOUTH, [(4, 1)]),
    }, [Fault(0.5, "partition", {"groups": [["R01"], ["R02"]]})], seconds=150)
    assert clean(fleet)
    assert all(a.visited == 1 for a in fleet.agents.values())
    assert "isolated" in rules(fleet)
    assert max(abs(r.v) for r in fleet.world.robots.values()) <= cfg.coordination.isolated_speed


def test_dead_robot_is_avoided_and_its_position_is_shared(cfg):
    fleet = meet(cfg, {
        "R01": ((13, 7), NORTH, [(13, 16)]), "R02": ((13, 1), NORTH, [(13, 12)]),
        "R03": ((30, 1), NORTH, []),
    }, [Fault(1.5, "fail_robot", {"robot_id": "R01"})],  seconds=60)
    # R01 never arrives, so the run lasts the full time.
    assert fleet.agents["R02"].visited == 1 and clean(fleet)
    body = fleet.world.robots["R01"].pose
    cell = fleet.world.layout.cell_at(body.x, body.y)
    assert any(abs(c.y - cell.y) <= 1 and c.x == cell.x for c in fleet.agents["R03"].nav.hazards)


def test_person_walking_in_the_lane(cfg):
    def person(fleet):
        path = [(10.5, 11.5), (16.5, 11.5)]
        fleet.world.add_obstacle(MovingObstacle("P1", path, speed=0.6))
    fleet = meet(cfg, {"R01": ((5, 11), EAST, [(24, 11)])}, before=person, seconds=90)
    assert fleet.agents["R01"].visited == 1
    assert not fleet.world.count("obstacle_collision")


def test_faulty_peer_messages_cannot_crash_a_robot(cfg):
    from backend.communication.codec import MsgType, Packet, encode
    fleet = Fleet(cfg)
    agent = fleet.add_robot("R01", Cell(5, 11))
    fleet.network.join("EVIL")
    for i, kind in enumerate(MsgType):
        for body in (None, {}, {"r": [(1,)], "u": 0}, {"b": [("x", 1)], "c": []}, [1, 2]):
            packet = Packet(kind, "EVIL", 0, i * 10 + fleet.world.clock.ticks, 0.0, body)
            fleet.network.send("EVIL", encode(packet), fleet.world.time)
            fleet.tick()
    assert agent.peers.stats.malformed > 0


@pytest.mark.parametrize("network", [
    {"loss": 0.01}, {"loss": 0.4, "burst_length": 3.0},
], ids=["normal", "bad-radio"])
def test_crowd_has_no_collisions_and_keeps_moving(network):
    from experiments.stress import trial
    row = trial((11, 8, 40.0, {"network": network}, None))
    assert row["robot_collisions"] == row["rack_collisions"] == 0
    assert row["visits"] >= 6


def test_a_moving_robot_keeps_the_cells_it_cannot_avoid(cfg):
    """Regression: a changed plan once made a fast robot give back a cell it then slid into."""
    fleet = Fleet(cfg)
    agent = fleet.add_robot("R01", Cell(5, 11), EAST)
    agent.visit([Cell(24, 11)])
    while fleet.world.robots["R01"].v < 1.4:
        fleet.tick()
    nav = agent.nav
    nav._held_back = lambda j, i, now: True  # from now on the plan says: let others go first
    pose = fleet.world.robots["R01"].pose
    held = {r for r, c in nav.book.claims.items() if c.held}
    fleet.run(4)
    after = fleet.world.robots["R01"]
    assert after.v == 0 and after.pose.x > pose.x + 0.5
    assert f"{int(after.pose.x)},11" in held
    assert abs(after.pose.x % 1 - 0.5) < 0.06  # it stopped at a cell centre, not between two


def test_whole_fleet_run_is_repeatable(cfg):
    from backend.simulation.trace import Trace

    def run():
        trace, fleet = Trace(), None
        fleet = Fleet(cfg, trace=trace)
        for i, x in enumerate((8, 12, 16)):
            fleet.add_robot(f"R{i}", Cell(x, 11), EAST).visit([Cell(28 - x, 12), Cell(4, 5)])
        fleet.run(20)
        return trace.digest
    assert run() == run()


@pytest.mark.parametrize("offset", [-0.4, -0.225, 0.225, 0.4])
def test_robot_that_restarts_between_cells_does_not_cut_the_corner(cfg, offset):
    """It wakes up beside a cell centre and its way leads into a one-cell bay."""
    fleet = Fleet(cfg)
    fleet.add_robot("R01", Cell(15, 1), WEST)
    robot = fleet.world.robots["R01"]
    robot.pose = Pose(15.5 + offset, 1.5, WEST)
    fleet._boot("R01").visit([Cell(15, 0)])
    fleet.run(25)
    assert fleet.agents["R01"].visited == 1 and clean(fleet)
