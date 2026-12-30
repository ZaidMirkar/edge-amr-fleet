import ast
import math
from pathlib import Path

import numpy as np
import pytest

from backend.core.config import load_config
from backend.core.types import Cell, Pose, VelocityCommand
from backend.environment.layout import StationKind
from backend.environment.obstacles import MovingObstacle
from backend.simulation.demo import ScriptedDriver
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.lockstep import LockstepRunner
from backend.simulation.physics import charge_rate, integrate, next_velocity, power_draw
from backend.simulation.sensors import SensorSuite
from backend.simulation.trace import Trace
from backend.simulation.world import World, WorldError

NORTH, SOUTH, EAST, WEST = math.pi / 2, -math.pi / 2, 0.0, math.pi


def drive(world, seconds, **commands):
    for robot_id, cmd in commands.items():
        world.command(robot_id, VelocityCommand(*cmd))
    for _ in range(round(seconds / world.dt)):
        world.step()


# -- physics ---------------------------------------------------------------------------------

def test_stopping_distance_matches_the_formula(cfg, world):
    world.add_robot("R01", Cell(5, 11), EAST)
    drive(world, 4, R01=(1.5, 0))
    start = world.robots["R01"].pose.x
    assert world.robots["R01"].v == pytest.approx(1.5)
    drive(world, 3, R01=(0, 0))
    expected = 1.5**2 / (2 * cfg.robot.max_brake)
    assert world.robots["R01"].pose.x - start == pytest.approx(expected, abs=0.02)


def test_limits_and_no_teleporting(cfg):
    """Random commands never exceed the speed or acceleration limits."""
    rng, v, w, pose, dt = np.random.default_rng(0), 0.0, 0.0, Pose(0, 0, 0), 0.025
    for _ in range(5000):
        nv, nw = next_velocity(v, w, VelocityCommand(*rng.uniform(-5, 5, 2)), cfg.robot, dt)
        assert abs(nv - v) <= max(cfg.robot.max_accel, cfg.robot.max_brake) * dt + 1e-12
        assert abs(nw - w) <= cfg.robot.max_turn_accel * dt + 1e-12
        new = integrate(pose, nv, nw, dt)
        assert math.dist(new[:2], pose[:2]) <= cfg.robot.max_speed * dt + 1e-12
        v, w, pose = nv, nw, new


def test_arc_integration_closes_a_circle():
    pose = Pose(1.0, 2.0, 0.3)
    for _ in range(100):
        pose = integrate(pose, 1.0, 2 * math.pi / 2.5, 0.025)
    assert pose == pytest.approx((1.0, 2.0, 0.3), abs=1e-9)


def test_battery_model(cfg):
    robot, battery = cfg.robot, cfg.battery
    assert power_draw(0, 0, 0, robot, battery) == battery.idle_power
    assert power_draw(1, 0, 60, robot, battery) > power_draw(1, 0, 0, robot, battery)
    assert power_draw(1, -1, 0, robot, battery) == battery.idle_power
    assert charge_rate(0.5, battery) == battery.charge_power
    assert battery.charge_power > charge_rate(0.9, battery) > charge_rate(0.99, battery) > 0
    assert charge_rate(1.0, battery) == 0


# -- world -----------------------------------------------------------------------------------

def test_head_on_collision_is_detected_once(world):
    world.add_robot("R01", Cell(5, 11), EAST)
    world.add_robot("R02", Cell(9, 11), WEST)
    drive(world, 6, R01=(1, 0), R02=(1, 0))
    assert world.count("robot_collision") == 1
    a, b = world.robots["R01"].pose, world.robots["R02"].pose
    assert math.dist(a[:2], b[:2]) >= 2 * world.cfg.robot.radius - 1e-6
    drive(world, 2, R01=(-1, 0))
    assert world.robots["R01"].pose.x < a.x - 0.5  # it can back away again


def test_near_miss_without_collision(world):
    world.add_robot("R01", Cell(5, 11), EAST)
    world.add_robot("R02", Cell(9, 11), WEST)
    r1 = world.robots["R01"]
    while world.robots["R02"].pose.x - r1.pose.x > 0.7 + 0.1 + r1.v**2 / 2:
        drive(world, world.dt, R01=(0.5, 0))
    drive(world, 2, R01=(0, 0))
    assert (world.count("near_miss"), world.count("robot_collision")) == (1, 0)


def test_robots_passing_in_a_cross_aisle_are_not_a_near_miss(world):
    world.add_robot("R01", Cell(5, 11), EAST)
    world.add_robot("R02", Cell(12, 12), WEST)
    drive(world, 5, R01=(1.5, 0), R02=(1.5, 0))
    assert world.count("near_miss") == world.count("robot_collision") == 0


def test_rack_collision_stops_the_robot(world):
    world.add_robot("R01", Cell(5, 11), NORTH)
    drive(world, 4, R01=(1, 0))
    assert world.count("rack_collision") == 1
    assert world.robots["R01"].pose.y <= 13 - world.cfg.robot.radius + 1e-6


def test_obstacle_collision_when_the_obstacle_does_not_yield(world):
    world.add_robot("R01", Cell(8, 11), EAST)
    path = [world.layout.centre(Cell(5, 11)), world.layout.centre(Cell(12, 11))]
    world.add_obstacle(MovingObstacle("P1", path, yields=False))
    drive(world, 4)
    assert world.count("obstacle_collision") == 1


def test_close_pair_filter_changes_nothing(cfg):
    """The filtered contact check must match a check of every pair, on crowded random motion."""
    class Exhaustive(World):
        def _close_pairs(self, before):
            names = list(before)
            return [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]

    traces = []
    for cls in (World, Exhaustive):
        world, rng, trace = cls(cfg), np.random.default_rng(3), Trace()
        for i in range(12):
            world.add_robot(f"R{i:02d}", Cell(4 + i, 11 + i % 2), float(rng.uniform(-3, 3)))
        for _ in range(400):
            for name in world.robots:
                world.command(name, VelocityCommand(*rng.uniform(-2, 2, 2)))
            for _ in range(5):
                world.step()
            trace.record(world)
        traces.append((trace.digest, world.events))
    assert traces[0] == traces[1]
    assert any(e.kind == "robot_collision" for e in traces[0][1])


def test_failed_robot_brakes_ignores_commands_and_goes_silent(world):
    world.add_robot("R01", Cell(5, 11), EAST)
    drive(world, 2, R01=(1, 0))
    world.fail_robot("R01")
    drive(world, 2, R01=(1, 0))
    assert world.robots["R01"].v == 0
    assert world.sense() == {}
    world.recover_robot("R01")
    assert "R01" in world.sense()


def test_empty_battery_is_a_failure(world):
    world.add_robot("R01", Cell(5, 11), soc=0.0001)
    drive(world, 5)
    assert world.robots["R01"].failed and world.events[-1].detail == "battery empty"
    with pytest.raises(WorldError):
        world.recover_robot("R01")


def test_charging_only_at_a_charger_and_stops_on_leaving(world):
    charger = world.layout.stations_of(StationKind.CHARGER)[0].cell
    world.add_robot("R01", charger, NORTH, soc=0.5)
    world.add_robot("R02", Cell(5, 11), soc=0.5)
    assert world.set_charging("R01", True) and not world.set_charging("R02", True)
    drive(world, 30)
    assert world.robots["R01"].soc == pytest.approx(0.5 + 600 * 30 / 3600 / 60, abs=1e-6)
    drive(world, 1, R01=(1, 0))
    assert not world.robots["R01"].charging


def test_only_one_robot_can_pick_an_item(world):
    cell = Cell(5, 11)
    world.add_robot("R01", cell)
    world.add_robot("R02", Cell(8, 11))
    world.spawn_item("I1", cell, 20)
    assert not world.pick("R02", "I1")
    assert world.pick("R01", "I1") and not world.pick("R01", "I1")
    assert world.robots["R01"].payload == 20 and world.items["I1"].cell is None
    assert world.drop("R01") and world.items["I1"].cell == cell
    assert not world.drop("R01")


def test_moving_robot_cannot_pick(world):
    world.add_robot("R01", Cell(5, 11), EAST)
    world.spawn_item("I1", Cell(5, 11), 20)
    drive(world, 0.3, R01=(1, 0))
    assert not world.pick("R01", "I1")


def test_invalid_scene_changes_are_rejected(world):
    world.add_robot("R01", Cell(5, 11))
    bad = [
        lambda: world.add_robot("R01", Cell(6, 11)),
        lambda: world.add_robot("R02", Cell(5, 11)),
        lambda: world.add_robot("R02", Cell(2, 5)),
        lambda: world.block_cells([Cell(5, 11)]),
        lambda: world.block_cells([Cell(2, 5)]),
        lambda: world.unblock_cells([Cell(6, 11)]),
        lambda: world.command("R99", VelocityCommand()),
        lambda: world.command("R01", VelocityCommand(math.nan, 0)),
        lambda: world.spawn_item("I1", Cell(6, 11), 1000),
        lambda: world.remove_obstacle("P9"),
    ]
    for action in bad:
        with pytest.raises(WorldError):
            action()


# -- sensors ---------------------------------------------------------------------------------

def test_scan_sees_robots_and_new_blockages_but_not_itself(cfg):
    quiet = load_config(overrides={"sensors": {"scan_noise": 0.0}})
    world = World(quiet)
    world.add_robot("R01", Cell(5, 11), EAST)
    world.add_robot("R02", Cell(9, 11), EAST)
    assert world.sense()["R01"].scan.ranges[0] == pytest.approx(4 - cfg.robot.radius)
    world.block_cells([Cell(7, 11)])
    assert world.sense()["R01"].scan.ranges[0] == pytest.approx(1.5)
    assert world.sense()["R01"].scan.ranges[30] == pytest.approx(1.5)  # rack to the north


def test_odometry_error_is_unbiased_and_grows(cfg):
    errors = {}
    for metres in (1, 16):
        samples = []
        for seed in range(400):
            suite = SensorSuite(cfg.sensors, seed, "R01")
            for _ in range(metres * 20):
                suite.accumulate(0.05, 0.0)
            samples.append(suite.odometry(1, 0).distance - metres)
        assert abs(np.mean(samples)) < 4 * np.std(samples) / math.sqrt(len(samples))
        errors[metres] = np.std(samples)
    assert errors[16] > 3 * errors[1]


def test_marker_fixes_once_per_visit_with_configured_dropout(world, cfg):
    suite = SensorSuite(cfg.sensors, 0, "R01")
    marker, plain = Pose(5.5, 11.5, 0), Pose(6.5, 11.5, 0)
    assert world.layout.has_marker(Cell(5, 11)) and not world.layout.has_marker(Cell(6, 11))
    fixes, visits = [], 3000
    for _ in range(visits):
        fixes.append(suite.marker(marker, world.layout))
        assert suite.marker(marker, world.layout) is None  # still the same visit
        assert suite.marker(plain, world.layout) is None
    got = [f for f in fixes if f]
    assert 1 - len(got) / visits == pytest.approx(cfg.sensors.marker_dropout, abs=0.025)
    assert np.std([f.pose.x for f in got]) == pytest.approx(cfg.sensors.marker_xy_noise, rel=0.1)


# -- runner ----------------------------------------------------------------------------------

def scripted_run(cfg, seconds=60, extra=False):
    world = World(cfg)
    world.add_robot("R01", Cell(5, 11), EAST)
    drivers = {"R01": ScriptedDriver(world, "R01", [Cell(5, 11), Cell(16, 6), Cell(1, 21)])}
    if extra:
        world.add_robot("R02", Cell(37, 21))
    faults = FaultSchedule([Fault(5.0, "block_cells", {"cells": [Cell(34, 5)]})])
    trace, frames = Trace(), []

    class Recorder:
        def step(self, frame):
            frames.append(frame)
            return drivers["R01"].step(frame)

    LockstepRunner(world, {"R01": Recorder()}, faults, trace).run(seconds)
    return world, trace, frames, drivers["R01"]


def test_same_seed_is_bit_identical_and_drivers_arrive(cfg):
    world, first, frames, driver = scripted_run(cfg)
    _, second, again, _ = scripted_run(cfg)
    assert driver.done and not world.count("rack_collision")
    assert first.digest == second.digest
    assert [f.odometry for f in frames] == [f.odometry for f in again]
    other = scripted_run(load_config(overrides={"seed": 2}))[2]
    assert [f.odometry for f in frames] != [f.odometry for f in other]


def test_adding_a_robot_does_not_change_another_robots_noise(cfg):
    alone, crowd = scripted_run(cfg, 20)[2], scripted_run(cfg, 20, extra=True)[2]
    assert [f.odometry for f in alone] == [f.odometry for f in crowd]
    assert [f.pose_fix for f in alone] == [f.pose_fix for f in crowd]


def test_scan_rate_and_fault_timing(cfg):
    world, _, frames, _ = scripted_run(cfg, 10)
    assert sum(f.scan is not None for f in frames) == 10 * cfg.simulation.scan_hz
    assert [e.time for e in world.events if e.kind == "blocked"] == [5.0]


def test_a_scheduled_pallet_waits_until_the_robot_has_passed(world):
    """A robot on the spot must not end the trial, and nothing drops inside the braking distance."""
    world.add_robot("R01", Cell(5, 11), EAST)
    faults = FaultSchedule([Fault(2.0, "block_cells", {"cells": [Cell(8, 11)]})])
    closed_at = None
    for _ in range(round(8 / world.dt)):
        faults.apply_due(world)
        if world.blocked_cells and closed_at is None:
            closed_at = world.robots["R01"].pose.x
        world.command("R01", VelocityCommand(1.5, 0))
        world.step()
    assert closed_at is not None and closed_at - world.cfg.robot.radius >= 9.0
    assert world.count("rack_collision") == 0


def test_unknown_fault_is_rejected():
    with pytest.raises(ValueError, match="unknown fault"):
        Fault(1.0, "explode")


def test_trace_csv(tmp_path, cfg):
    _, trace, _, _ = scripted_run(cfg, 1)
    trace.write_csv(tmp_path / "t.csv")
    lines = (tmp_path / "t.csv").read_text("utf-8").splitlines()
    assert len(lines) == 21 and lines[0].startswith("time,robot,x,y")


# -- architecture ----------------------------------------------------------------------------

def test_only_simulation_side_code_imports_the_simulator():
    """The world must not leak into agent code. New agent packages are covered automatically."""
    root = Path(__file__).resolve().parents[1] / "backend"
    allowed = {"simulation", "analytics", "gateway", "main.py"}
    for path in root.rglob("*.py"):
        if path.relative_to(root).parts[0] in allowed:
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
            assert not any(n.startswith("backend.simulation") for n in names), path


def test_a_pallet_that_is_cleared_while_it_waits_is_never_dropped(world):
    world.add_robot("R01", Cell(4, 7))
    cells = {"cells": [Cell(4, 7)]}
    faults = FaultSchedule([Fault(0.0, "block_cells", cells), Fault(0.1, "unblock_cells", cells)])
    for _ in range(10):
        faults.apply_due(world)
        world.step()
    assert not world.blocked_cells and not faults._pending
