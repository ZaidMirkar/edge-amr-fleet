"""People in the hall obey the same physics as everything else."""

from __future__ import annotations

import math

import numpy as np
import pytest

from backend.core.types import Cell, VelocityCommand
from backend.environment.layout import StationKind, ZoneKind
from backend.environment.obstacles import MovingObstacle
from backend.environment.people import NoWay, Person, nearest_free
from backend.simulation.fleet import Fleet
from backend.simulation.workload import make_tasks
from backend.simulation.world import World


def person(world: World, name: str, a: tuple[int, int], b: tuple[int, int], **extra) -> Person:
    walker = Person(name, [world.layout.centre(Cell(*c)) for c in (a, b)], world.blocked, **extra)
    world.add_obstacle(walker)
    return walker


def watch(world: World, seconds: float) -> dict[str, set[Cell]]:
    """Runs the world and checks after every step that nobody overlaps a rack or each other."""
    seen: dict[str, set[Cell]] = {name: set() for name in world.obstacles}
    for _ in range(round(seconds / world.dt)):
        world.step()
        discs = world._discs()
        for name, o in world.obstacles.items():
            assert world._rack_clearance(o.x, o.y, o.radius) > -1e-6, (name, o.x, o.y)
            seen[name].add(world.layout.cell_at(o.x, o.y))
        for i, (a, ax, ay, ar) in enumerate(discs):
            for b, bx, by, br in discs[i + 1:]:
                assert math.hypot(ax - bx, ay - by) > ar + br - 1e-6, (a, b)
    return seen


def test_person_walks_around_the_racks_and_back(cfg):
    world = World(cfg)
    a, b = Cell(4, 5), Cell(13, 18)  # aisles in different blocks, racks in between
    person(world, "P1", a, b, speed=1.5)
    assert b in watch(world, 25)["P1"]
    assert a in watch(world, 25)["P1"]


@pytest.mark.parametrize("seed", range(4))
def test_random_walks_never_touch_anything(cfg, seed):
    world, rng = World(cfg), np.random.default_rng(seed)
    free = [Cell(int(x), int(y)) for x, y in np.argwhere(~world.blocked)]
    order = [free[int(i)] for i in rng.permutation(len(free))]
    for i in range(6):
        person(world, f"P{i}", order[2 * i], order[2 * i + 1], speed=1.4)
    world.block_cells(order[20:26])
    watch(world, 40)


def test_dropped_obstacle_is_walked_around(cfg):
    world = World(cfg)
    person(world, "P1", (4, 4), (4, 9), speed=1.0)
    world.block_cells([Cell(4, 7)])
    assert Cell(4, 9) in watch(world, 60)["P1"]  # the long way, through the next aisle


def test_two_people_meeting_in_an_aisle_do_not_stand_there_for_ever(cfg):
    world = World(cfg)
    person(world, "P1", (4, 2), (4, 12), speed=1.0)
    person(world, "P2", (4, 12), (4, 2), speed=1.0)
    watch(world, 90)
    places = watch(world, 20)
    assert len(places["P1"]) > 2 and len(places["P2"]) > 2  # both are still walking


def test_person_goes_around_a_robot_that_stands_in_the_lane(cfg):
    world = World(cfg)
    world.add_robot("R01", Cell(10, 11))
    person(world, "P1", (6, 11), (14, 11), speed=1.0)
    assert Cell(14, 11) in watch(world, 25)["P1"]
    assert world.count("obstacle_collision") == 0


def test_even_a_careless_obstacle_cannot_enter_a_rack(cfg):
    world = World(cfg)
    a, b = (world.layout.centre(Cell(x, 5)) for x in (4, 7))
    world.add_obstacle(MovingObstacle("C1", [a, b], yields=False))
    watch(world, 5)


def test_places_without_a_connection_are_refused(cfg):
    world = World(cfg)
    world.block_cells([Cell(4, 3), Cell(4, 5)])
    with pytest.raises(NoWay):
        person(world, "P1", (4, 4), (10, 1))
    assert nearest_free(world.blocked, Cell(5, 6)) == Cell(4, 6)


def test_people_let_approaching_robots_pass(cfg):
    """A person at the mouth of an aisle must not step in front of a robot that cannot stop."""
    world = World(cfg)
    world.add_robot("R01", Cell(12, 11), theta=math.pi)
    robot = world.robots["R01"]
    robot.v = 1.5
    world.command("R01", VelocityCommand(1.5, 0.0))
    walker = person(world, "P1", (10, 10), (10, 13), speed=1.4)
    for _ in range(round(4 / world.dt)):
        world.step()
        if walker.y > 11.0:
            assert robot.pose.x < 10.0  # it has passed
    assert walker.y > 12 and not [e for e in world.events if "collision" in e.kind]


def test_people_among_a_working_fleet(cfg):
    fleet = Fleet(cfg)
    world = fleet.world
    parking = world.layout.stations_of(StationKind.PARKING)
    for i, station in enumerate(parking[:4], start=1):
        fleet.add_robot(f"R0{i}", station.cell)
    fleet.add_tasks(make_tasks(world.layout, 2, 20))
    lanes = [c for z in world.layout.zones.values() if z.kind is not ZoneKind.BAY for c in z.cells]
    rng = np.random.default_rng(2)
    for i in range(8):
        a, b = (lanes[int(k)] for k in rng.choice(len(lanes), 2, replace=False))
        person(world, f"P{i}", a, b, speed=1.0)
    fleet.run(60)
    assert not [e for e in world.events if "collision" in e.kind]


def test_person_turns_back_if_the_goal_is_blocked(cfg):
    world = World(cfg)
    walker = person(world, "P1", (4, 5), (4, 12), speed=1.0)
    for _ in range(80):
        world.step()
    world.block_cells([Cell(4, 12)])
    assert Cell(4, 5) in watch(world, 30)[walker.id]
