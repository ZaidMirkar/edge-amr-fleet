"""Emergency stop, restricted zones, the controllable warehouse and the observing gateway."""

import asyncio
import math
import time
from types import SimpleNamespace

import msgpack
import pytest
from fastapi.testclient import TestClient

from backend.agents.site_rules import SiteRules
from backend.core.config import DEFAULT_CONFIG
from backend.core.types import Cell, OperatingState
from backend.environment.layout import StationKind
from backend.gateway.app import Gateway, create_app, same_origin
from backend.simulation.faults import FaultSchedule
from backend.simulation.fleet import Fleet
from backend.simulation.session import RequestError, Session
from backend.simulation.workload import make_tasks


def fleet_with_jobs(cfg, robots=3, jobs=6, faults=()):
    fleet = Fleet(cfg, FaultSchedule(faults))
    for i, station in enumerate(fleet.world.layout.stations_of(StationKind.PARKING)[:robots]):
        fleet.add_robot(f"R0{i + 1}", station.cell)
    fleet.add_tasks(make_tasks(fleet.world.layout, 3, jobs))
    return fleet


def test_emergency_stop_halts_everybody_and_work_resumes(cfg):
    fleet = fleet_with_jobs(cfg)
    fleet.run(10)
    assert max(r.v for r in fleet.world.robots.values()) > 1
    fleet.set_rules(stop=True)
    fleet.run(3)
    before = [r.distance for r in fleet.world.robots.values()]
    fleet.run(5)
    assert [r.distance for r in fleet.world.robots.values()] == before
    assert {a.state for a in fleet.agents.values()} == {OperatingState.EMERGENCY_STOP}
    fleet.set_rules(stop=False)
    fleet.run(200)
    assert fleet.all_done
    assert not [e for e in fleet.world.events if "collision" in e.kind]


def test_stop_reaches_a_robot_that_cannot_hear_the_operator(cfg):
    """R01 is out of the operator's reach but hears R02, which passes the order on."""
    fleet = fleet_with_jobs(cfg)
    hear = fleet.network.connected
    fleet.network.connected = lambda a, b: {a, b} != {"OPERATOR", "R01"} and hear(a, b)
    fleet.run(8)
    fleet.set_rules(stop=True)
    fleet.run(3)
    assert fleet.agents["R01"].rules.stop and fleet.world.robots["R01"].v == 0


def test_restricted_zone_is_not_entered_and_can_be_left(cfg):
    fleet = Fleet(cfg)
    zone = {"north": [Cell(4, y) for y in range(3, 11)]}
    outside = fleet.add_robot("R01", Cell(4, 1))
    inside = fleet.add_robot("R02", Cell(4, 7))
    outside.visit([Cell(4, 12)])
    inside.visit([Cell(10, 12)])
    fleet.set_rules(zones=zone)
    entered = False
    for _ in range(60 * 20):
        fleet.tick()
        pose = fleet.world.robots["R01"].pose
        entered |= Cell(int(pose.x), int(pose.y)) in zone["north"]
    assert outside.visited == inside.visited == 1 and not entered


def test_rules_keep_the_newest_version_whoever_repeats_it(cfg):
    agent = Fleet(cfg).add_robot("R01", Cell(4, 1))
    agent._obey(SiteRules(5, True), 0.0)
    agent._obey(SiteRules(4, False), 0.0)
    assert agent.rules.stop
    rules = SiteRules(9, False, (("a", frozenset({Cell(1, 2)})),))
    assert SiteRules.parse(msgpack.unpackb(msgpack.packb(rules.body()))) == rules


def test_other_websites_are_refused():
    assert same_origin(None, "localhost:8000")
    assert same_origin("http://localhost:8000", "localhost:8000")
    assert not same_origin("http://evil.example", "localhost:8000")
    assert not same_origin("null", "localhost:8000")


@pytest.fixture(scope="module")
def warehouse():
    """A real warehouse process loop in a thread, with one process per robot."""
    import threading
    session = Session(port=0, robots=3, tasks=4, seed=2)
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            session.step()
    thread = threading.Thread(target=loop)
    thread.start()
    yield session
    stop.set()
    thread.join()
    session.close()


def wait_for(client, condition, seconds=15.0):
    with client.websocket_connect("/ws") as socket:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            snap = socket.receive_json()
            if condition(snap):
                return snap
    raise AssertionError("condition not reached")


def test_dashboard_end_to_end(warehouse):
    def post(command, **args):
        return client.post(f"/api/command/{command}", json=args)

    with TestClient(create_app(Gateway(DEFAULT_CONFIG, warehouse.address))) as client:
        plan = client.get("/api/layout").json()
        assert plan["width"] == 39 and len(plan["stations"]) == 38
        snap = wait_for(client, lambda s: len(s["robots"]) == 3 and s["tasks"]
                        and all(r["phase"] and r["path"] for r in s["robots"]))
        assert snap["online"] and all(r["link"] == "ALIVE" for r in snap["robots"])
        assert max(r["twin_error"] for r in snap["robots"]) < 0.3
        assert any("lowest estimated" in d["text"] for d in client.get("/api/log").json())

        assert post("block", cells=[[13, 8]]).status_code == 200
        wait_for(client, lambda s: s["blocked"] == [[13, 8]])
        assert post("unblock").status_code == 200
        bad = post("block", cells=[[0, 99]])
        assert bad.status_code == 400 and bad.json()["detail"]
        assert post("nonsense").status_code == 400
        assert post("add_task", pickup=[13, 6], drop=[13, 6]).status_code == 400
        assert post("add_task", pickup=[13, 6], drop=[12, 6]).status_code == 400  # in a rack
        assert post("obstacle", path=[[13, 6], [13, 6]]).status_code == 400
        drop = next([s["x"], s["y"]] for s in plan["stations"] if s["kind"] == "DROP")
        assert post("add_task", pickup=[13, 6], drop=[5, 0]).status_code == 400  # a robot's bay
        assert post("add_task", pickup=[13, 6], drop=drop).json()["message"].endswith("announced")
        refused = client.post("/api/command/pause", json={}, headers={"origin": "http://evil.test"})
        assert refused.status_code == 403

        post("estop", on=True)
        wait_for(client, lambda s: all(r["state"] == "EMERGENCY_STOP" and abs(r["v"]) < 0.01
                                       for r in s["robots"]))
        post("estop", on=False)
        wait_for(client, lambda s: any(r["v"] > 0.5 for r in s["robots"]))

        post("pause")
        snap = wait_for(client, lambda s: s["paused"])
        time.sleep(0.5)
        assert wait_for(client, lambda s: True)["time"] - snap["time"] < 0.2
        post("start")

        post("fail_robot", robot="R02")
        wait_for(client, lambda s: [r["state"] for r in s["robots"]][1] == "OFFLINE")
        post("recover_robot", robot="R02")
        wait_for(client, lambda s: [r["link"] for r in s["robots"]][1] == "ALIVE")
        assert post("add_robot").json()["message"].startswith("R04 joined")
        wait_for(client, lambda s: len(s["robots"]) == 4)

        assert post("reset", robots=2, tasks=2, method="B0", seed=5).status_code == 200
        snap = wait_for(client, lambda s: s["setup"]["method"] == "B0" and len(s["robots"]) == 2)
        assert snap["time"] < 10


def test_fleet_works_without_the_gateway(warehouse):
    """The gateway of the previous test is gone. Robots must not care."""
    before = {r.id: r.distance for r in warehouse.server.world.robots.values()}
    warehouse.server.source.add([])
    time.sleep(8)
    world = warehouse.server.world
    assert any(r.distance > before.get(r.id, 0) + 2 for r in world.robots.values())
    assert not [e for e in world.events if "collision" in e.kind]


def test_gateway_can_watch_robots_outside_the_simulator(cfg):
    """Only the robots' addresses are given, as it would be with physical robots."""
    from backend.simulation.server import WorldServer
    server = WorldServer(cfg)
    try:
        for i in (1, 2):
            server.add_robot(f"R0{i}", server.world.layout.stations[f"PK{i}"].cell)
        server.wait_until_connected()
        robots = {r: ("127.0.0.1", b.port) for r, b in server.bodies.items()}
        gateway = Gateway(DEFAULT_CONFIG, ("127.0.0.1", 9), robots)
        with TestClient(create_app(gateway)) as client, client.websocket_connect("/ws") as socket:
            for _ in range(80):
                server.tick()
            for _ in range(30):
                snap = socket.receive_json()
            assert [r["link"] for r in snap["robots"]] == ["ALIVE", "ALIVE"]
            assert not snap["simulated"] and "twin_error" not in snap["robots"][0]
            assert client.post("/api/command/pause", json={}).status_code == 400
    finally:
        server.close()


def test_gateway_survives_without_a_warehouse():
    gateway = Gateway(DEFAULT_CONFIG, ("127.0.0.1", 9))
    with TestClient(create_app(gateway)) as client:
        assert client.get("/api/history").json() == []
        assert client.post("/api/command/estop", json={"on": True}).status_code == 200
        assert not gateway.online
        with pytest.raises(ValueError):
            asyncio.run(_ask(gateway))


async def _ask(gateway):
    gateway._control.close()
    await gateway.request("pause", {})


def test_nothing_appears_inside_the_braking_distance(cfg):
    """What the operator controls accept in front of a moving robot, the robot can stop for."""
    fleet = fleet_with_jobs(cfg, robots=1, jobs=8)
    world = fleet.world
    desk = SimpleNamespace(server=SimpleNamespace(world=world, cfg=cfg))
    refused = accepted = 0
    for _ in range(60):
        fleet.run(1)
        robot = world.robots["R01"]
        if robot.v < 0.5:
            continue
        x, y, heading = robot.pose
        for metres in (1, 2, 3):
            cell = world.layout.cell_at(x + metres * math.cos(heading),
                                        y + metres * math.sin(heading))
            if not world.layout.is_free(cell):
                break
            try:
                Session._require_warning_time(desk, [cell])
            except RequestError:
                refused += 1
                continue
            world.block_cells([cell])  # the closest place that is accepted
            accepted += 1
            fleet.run(3)
            world.unblock_cells([cell])
            break
    assert refused > 3 and accepted > 3
    assert not [e for e in world.events if "collision" in e.kind]
