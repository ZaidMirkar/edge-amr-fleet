import math

import numpy as np
import pytest

from backend.agents.decision_log import DecisionLog
from backend.agents.localization import Localizer
from backend.agents.perception import Perception
from backend.agents.tracking import PathTracker
from backend.collision_avoidance.shield import safe_speed, stopping_distance
from backend.communication.codec import MsgType, Packet, encode
from backend.core.config import load_config
from backend.core.types import Cell, Odometry, Pose, PoseFix
from backend.environment.layout import StationKind
from backend.environment.obstacles import MovingObstacle
from backend.hal.hardware_template import HardwareDriver
from backend.simulation.demo import RouteFollower, full_route
from backend.simulation.fleet import Fleet
from backend.simulation.world import World


def make(cfg, routes, seconds, prepare=None):
    """Run agents along fixed routes and return the world, agents and position errors."""
    runner, errors = Fleet(cfg, make_agent=RouteFollower), []
    world, agents = runner.world, runner.agents
    for robot_id, stops in routes.items():
        agent = runner.add_robot(robot_id, stops[0])
        agent.tracker.set_path(full_route(world.layout, stops))
    if prepare:
        prepare(world)
    for _ in range(round(seconds * cfg.simulation.control_hz)):
        truth = {r: world.robots[r].pose for r in agents}  # what the sensors are about to measure
        runner.tick()
        errors.extend(math.dist(truth[r][:2], a.pose[:2]) for r, a in agents.items())
    return world, agents, errors


# -- localization ------------------------------------------------------------------------------

def test_uncertainty_grows_with_motion_and_shrinks_at_a_marker(cfg):
    loc = Localizer(Pose(0, 0, 0), cfg.sensors)
    start = loc.xy_std
    for _ in range(100):
        loc.predict(Odometry(0.1, 0.0, 1, 0))
    grown = loc.xy_std
    assert grown > start and loc.pose.x == pytest.approx(10)
    assert loc.correct(PoseFix(Pose(10.05, 0.02, 0.0), 0.01, 0.01))
    assert loc.xy_std < 0.011 < grown


def test_outlier_marker_is_rejected_but_persistent_disagreement_resets(cfg):
    loc = Localizer(Pose(5, 5, 0), cfg.sensors)
    far = PoseFix(Pose(9, 9, 1), 0.01, 0.01)
    assert not loc.correct(far) and not loc.correct(far)
    assert loc.pose == Pose(5, 5, 0)
    assert loc.correct(far) and loc.pose == far.pose


def test_heading_wraps_correctly(cfg):
    loc = Localizer(Pose(0, 0, math.pi - 0.005), cfg.sensors)
    assert loc.correct(PoseFix(Pose(0, 0, -math.pi + 0.005), 0.01, 0.01))
    assert abs(abs(loc.pose.theta) - math.pi) < 0.01


def test_scan_matching_corrects_a_wrong_pose(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(4, 3), math.pi / 2)
    loc = Localizer(Pose(4.58, 3.42, math.pi / 2 + 0.03), cfg.sensors, start_std=0.1)
    for _ in range(10):
        loc._moved = True
        loc.match_scan(world.sense()["R01"].scan, world.layout)
    assert math.dist(loc.pose[:2], (4.5, 3.5)) < 0.02
    assert loc.pose.theta == pytest.approx(math.pi / 2, abs=0.01)


def test_scan_matching_ignores_objects_that_are_not_on_the_plan(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(5, 11), 0.0)
    world.add_robot("R02", Cell(6, 11), 0.0)
    world.add_robot("R03", Cell(5, 12), 0.0)
    loc = Localizer(Pose(5.5, 11.5, 0.0), cfg.sensors)
    for _ in range(10):
        loc._moved = True
        loc.match_scan(world.sense()["R01"].scan, world.layout)
    assert math.dist(loc.pose[:2], (5.5, 11.5)) < 0.02


# -- shield and tracking -----------------------------------------------------------------------

def test_safe_speed_inverts_stopping_distance():
    for v in np.linspace(0.01, 1.5, 20):
        assert safe_speed(stopping_distance(v, 1.0, 0.15), 1.0, 0.15) == pytest.approx(v)
    assert stopping_distance(1.5, 1.0, 0.15) == pytest.approx(1.35)
    assert safe_speed(-0.1, 1.0, 0.15) == 0


def test_path_must_be_connected(world):
    tracker = PathTracker(world.layout, world.cfg.robot, 1.5)
    with pytest.raises(ValueError):
        tracker.set_path([Cell(5, 11), Cell(7, 11)])


def test_tracker_never_passes_its_limit(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(5, 11), 0.0)
    tracker = PathTracker(world.layout, cfg.robot, 1.5)
    tracker.set_path([Cell(x, 11) for x in range(5, 15)])
    body, furthest = world.robots["R01"], 0.0
    for _ in range(300):
        world.command("R01", tracker.step(body.pose, body.v, 4, 1.5))
        world.step()
        world.step()
        furthest = max(furthest, body.pose.x)
    assert furthest == pytest.approx(9.5, abs=0.06)


# -- perception --------------------------------------------------------------------------------

def test_blocked_cell_is_found_and_cleared(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(4, 3), math.pi / 2)
    view = Perception(world.layout, 0.5, cfg.simulation.scan_hz)
    pose = world.robots["R01"].pose
    for _ in range(10):
        view.update(pose, world.sense()["R01"].scan)
    assert not view.blocked and not view.foreign.any()
    world.block_cells([Cell(4, 7)])
    for _ in range(4):
        assert not view.update(pose, world.sense()["R01"].scan)
    assert view.update(pose, world.sense()["R01"].scan) and view.blocked == {Cell(4, 7)}
    world.unblock_cells([Cell(4, 7)])
    for _ in range(10):
        view.update(pose, world.sense()["R01"].scan)
    assert not view.blocked


def test_known_peers_are_not_blockages(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(4, 3), math.pi / 2)
    world.add_robot("R02", Cell(4, 6))
    view = Perception(world.layout, 0.3, cfg.simulation.scan_hz)
    pose, peer = world.robots["R01"].pose, world.robots["R02"].pose[:2]
    for _ in range(10):
        view.update(pose, world.sense()["R01"].scan, [peer])
    assert view.foreign.any() and not view.blocked
    for _ in range(10):
        view.update(pose, world.sense()["R01"].scan)
    assert Cell(4, 6) in view.blocked


# -- whole agent -------------------------------------------------------------------------------

def test_three_agents_complete_routes_on_estimated_pose(cfg):
    for seed in (1, 2, 3):
        cfg = load_config(overrides={"seed": seed})
        world = World(cfg)
        s, col = world.layout.stations, world.layout.aisle_columns
        routes = {
            "R01": [s["PK1"].cell, Cell(col[1], 16), s["DR1"].cell],
            "R02": [s["LD2"].cell, Cell(col[5], 6), s["DR3"].cell],
            "R03": [s["LD4"].cell, Cell(col[9], 15), s["DR6"].cell],
        }
        world, agents, errors = make(cfg, routes, 60)
        assert all(a.tracker.done for a in agents.values())
        assert not [e for e in world.events if "collision" in e.kind]
        assert max(errors) < 0.10
        for r in agents:
            assert math.dist(world.robots[r].pose[:2], world.layout.centre(routes[r][-1])) < 0.08


def test_shield_stops_before_an_unseen_pallet(cfg):
    """The route ignores the pallet, so only the shield can prevent a collision."""
    routes = {"R01": [Cell(4, 2), Cell(4, 12)]}
    world, _, _ = make(cfg, routes, 20, lambda w: w.block_cells([Cell(4, 8)]))
    assert not world.count("rack_collision")
    assert 7.3 < world.robots["R01"].pose.y < 7.65


def test_shield_prevents_head_on_collision_without_communication(cfg):
    routes = {"R01": [Cell(4, 2), Cell(4, 12)], "R02": [Cell(4, 12), Cell(4, 2)]}
    world, _, _ = make(cfg, routes, 20)
    assert not world.count("robot_collision")
    assert abs(world.robots["R01"].pose.y - world.robots["R02"].pose.y) > 0.7


def test_shield_stops_for_a_crossing_person(cfg):
    def person(world):
        world.add_obstacle(MovingObstacle("P1", [(9.5, 11.5), (9.5, 12.5)], speed=0.4))
    routes = {"R01": [Cell(2, 11), Cell(20, 11)]}
    world, agents, _ = make(cfg, routes, 60, person)
    assert not world.count("obstacle_collision")
    assert agents["R01"].tracker.done


def test_agent_pair_run_is_repeatable(cfg):
    routes = {"R01": [Cell(4, 2), Cell(4, 12)], "R02": [Cell(4, 12), Cell(4, 2)]}
    first, second = make(cfg, routes, 10)[0], make(cfg, routes, 10)[0]
    assert first.robots["R01"].pose == second.robots["R01"].pose


def test_decision_text_comes_from_values():
    log = DecisionLog("R07")
    record = log.add(1.0, "reroute_blocked", cell=(1, 2), zone="B3")
    assert record.text == "R07 rerouted because cell (1, 2) in B3 is blocked."
    assert log.drain() == [record] and log.drain() == []
    with pytest.raises(KeyError):
        log.add(1.0, "made_up_rule")
    with pytest.raises(KeyError):
        log.add(1.0, "reroute_blocked")


def test_hardware_template_does_not_pretend_to_work():
    with pytest.raises(NotImplementedError):
        HardwareDriver().read()


def test_actions_through_the_actuator_command(cfg):
    from backend.core.types import ActuatorCommand
    world = World(cfg)
    charger = world.layout.stations_of(StationKind.CHARGER)[0].cell
    world.add_robot("R01", charger, soc=0.5)
    world.spawn_item("I1", charger, 10)
    world.apply("R01", ActuatorCommand(action="pick", item="I1"))
    world.apply("R01", ActuatorCommand(action="charge"))
    frame = world.sense()["R01"]
    assert frame.item == "I1" and frame.charging
    world.apply("R01", ActuatorCommand(action="drop"))
    assert world.sense()["R01"].item is None


STATE = {"p": (8.5, 11.5, 0.0), "v": 0.0, "n": 1, "c": [], "k": {}, "w": (), "ws": 0, "cy": False,
         "pk": False, "a": False}
ROW = ("T9", 4, 20, 3, 0, 10.0, 1.0, 100.0, 0, 0, "", 0.0)


def _row(place, value):
    return {"t": [(*ROW[:place], value, *ROW[place + 1:])], "b": [], "c": None}


@pytest.mark.parametrize("kind, body", [
    (MsgType.STATE, {**STATE, "k": None}), (MsgType.STATE, {**STATE, "k": {"R01": 5}}),
    (MsgType.STATE, {**STATE, "p": ("a", 1, 2)}), (MsgType.STATE, {**STATE, "v": "x"}),
    (MsgType.STATE, {**STATE, "p": (float("inf"), 1.0, 2.0)}),
    (MsgType.STATE, {**STATE, "c": [("a,b", 0, 1, True)]}),
    (MsgType.STATE, {**STATE, "c": [(5, 0, 1, True)]}),
    (MsgType.STATE, {**STATE, "c": [("6,11", 0, "x", False)]}),
    (MsgType.INTENT, {"u": "x", "r": []}), (MsgType.INTENT, {"u": 0, "r": [("a", 11, 0, 10)]}),
    (MsgType.TASKS, _row(1, "a")), (MsgType.TASKS, _row(1, 4.5)),
    (MsgType.TASKS, _row(9, float("inf"))), (MsgType.TASKS, _row(0, "T" * 1200)),
    (MsgType.TASKS, {"t": [], "b": [], "c": ("C99", 0.1)}),
    (MsgType.RULES, {"v": float("inf"), "s": False, "z": []}),
])
def test_wrong_types_are_refused_on_arrival(cfg, kind, body):
    """Stored unchecked, each of these once crashed the robot in a later step."""
    fleet = Fleet(cfg)
    fleet.add_robot("R01", Cell(5, 11), 0.0)
    fleet.network.join("ODD")
    agent = fleet.agents["R01"]
    agent.visit([Cell(24, 11)])
    fleet.network.send("ODD", encode(Packet(MsgType.STATE, "ODD", 0, 0, 0.0, STATE)), 0.0)
    fleet.run(0.5)
    now = fleet.world.time
    fleet.network.send("ODD", encode(Packet(kind, "ODD", 0, 1, now, body)), now)
    fleet.run(1.0)
    assert agent.peers.stats.malformed == 1


def test_unheard_decisions_do_not_pile_up():
    log = DecisionLog("R01", keep=5)
    for i in range(20):
        log.add(float(i), "released")
    assert [d.time for d in log.drain()] == [15, 16, 17, 18, 19] and log.drain() == []
