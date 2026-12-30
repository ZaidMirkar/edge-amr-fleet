"""Tests with real processes and real sockets. They run in real time, so they are kept short."""

import socket
import time

import msgpack
import numpy as np
import pytest

from backend.communication.codec import MsgType
from backend.communication.radio import Radio
from backend.communication.udp import UdpTransport
from backend.core.config import DEFAULT_CONFIG
from backend.core.types import Cell, Odometry, Pose, PoseFix, RangeScan, SensorFrame
from backend.hal.remote import pack_frame, unpack_frame
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.fleet import Fleet
from backend.simulation.server import Body, WorldServer
from backend.simulation.session import RequestError, Session


def test_frame_survives_the_wire():
    scan = RangeScan(np.arange(4) * np.pi / 2, np.array([1.0, 2.5, 6.0, 0.25]), 6.0)
    frame = SensorFrame(
        1.5, Odometry(0.1, 0.2, 0.3, 0.4), 0.5, 20.0, "T1", True, PoseFix(Pose(1, 2, 3), 0.1, 0.2),
        scan,
    )
    again = unpack_frame(pack_frame(frame))
    np.testing.assert_allclose(again.scan.ranges, scan.ranges)
    np.testing.assert_allclose(again.scan.angles, scan.angles)
    assert (again.odometry, again.pose_fix, again.item) == (frame.odometry, frame.pose_fix, "T1")


def test_simulated_partition_is_noticed_and_heals(cfg):
    faults = FaultSchedule([
        Fault(3.0, "partition", {"groups": [["R01"]]}), Fault(9.0, "heal"),
    ])
    fleet = Fleet(cfg, faults)
    for i in (1, 2, 3):
        fleet.add_robot(f"R0{i}", fleet.world.layout.stations[f"PK{i}"].cell)
    fleet.run(2)
    assert not any(a.isolated for a in fleet.agents.values())
    fleet.run(6)
    assert [a.isolated for a in fleet.agents.values()] == [True, False, False]
    fleet.run(3)
    assert not any(a.isolated for a in fleet.agents.values())
    rules = [d.rule for d in fleet.agents["R01"].log.recent]
    assert rules[:5] == ["peer_found"] * 2 + ["peer_lost"] * 2 + ["isolated"]
    assert sorted(rules[5:]) == ["peer_found"] * 2 + ["reconnected"]  # peers return one by one


def test_restarted_robot_is_accepted_again(cfg):
    faults = FaultSchedule([
        Fault(2.0, "fail_robot", {"robot_id": "R01"}),
        Fault(7.0, "recover_robot", {"robot_id": "R01"}),
    ])
    fleet = Fleet(cfg, faults)
    for i in (1, 2):
        fleet.add_robot(f"R0{i}", fleet.world.layout.stations[f"PK{i}"].cell)
    fleet.run(6)
    assert fleet.agents["R02"].isolated
    fleet.run(2)
    assert not fleet.agents["R02"].isolated and fleet.agents["R02"].peers.peers["R01"].boot == 1


def test_three_processes_talk_directly_and_notice_a_killed_one(cfg):
    ear = UdpTransport(("127.0.0.1", 0))
    listener = Radio("observer", cfg.communication, 0)
    server = WorldServer(cfg, observer=ear.address)
    senders = {}
    isolated = {}

    def listen(seconds):
        for _ in range(round(seconds * cfg.simulation.control_hz)):
            server.tick()
            got = ear.receive()
            senders.update({address: True for _, address in got})
            for packet in listener.receive([d for d, _ in got], time.monotonic()):
                if packet.type is MsgType.STATE:
                    isolated[packet.sender] = packet.body["i"]

    try:
        for i in (1, 2, 3):
            server.add_robot(f"R0{i}", server.world.layout.stations[f"PK{i}"].cell)
        server.wait_until_connected()
        pids = {b.process.pid for b in server.bodies.values()}
        listen(2.0)
        assert len(pids) == 3 and len(senders) == 3
        assert isolated == {"R01": False, "R02": False, "R03": False}
        server.kill_process("R03")
        listen(1.0)
        server.conditions.partition([["R01"]])  # now nobody can hear anybody
        listen(4.0)
        assert isolated["R01"] and isolated["R02"]
        server.conditions.heal()
        listen(1.0)
        assert not isolated["R01"] and not isolated["R02"]
    finally:
        server.close()
        ear.close()
    assert all(b.process.poll() is not None for b in server.bodies.values())


def test_beams_that_hit_nothing_stay_so_on_the_wire():
    scan = RangeScan(np.zeros(3), np.full(3, 4.1), 4.1)  # 4.1 becomes smaller in 4 bytes
    frame = SensorFrame(0.0, Odometry(0, 0, 0, 0), 1.0, 0.0, scan=scan)
    assert (unpack_frame(pack_frame(frame)).scan.ranges == 4.1).all()


@pytest.mark.parametrize("message", [
    ["R01", float("nan"), 0, None, None, False], ["R01", 0, 0, "dance", None, False],
    ["R01", 0, 0, "pick", [1], False], 5,
])
def test_impossible_commands_do_not_stop_the_server(cfg, message):
    server = WorldServer(cfg)
    try:
        server.world.add_robot("R01", Cell(4, 7))
        server.bodies["R01"] = Body()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(msgpack.packb(message), ("127.0.0.1", server.port))
            time.sleep(0.05)
        server._receive()
        assert server.bodies["R01"].address is None
    finally:
        server.close()


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setattr(WorldServer, "_spawn", lambda self, robot_id: None)
    monkeypatch.setattr(WorldServer, "wait_until_connected", lambda self: None)
    service = Session(port=0, robots=1, tasks=0, paused=True)
    yield service
    service.close()


@pytest.mark.parametrize("command,values", [
    ("block", {"cells": [[float("inf"), 0]]}), ("reset", {"seed": float("inf")}),
    ("reset", {"robots": 2.5}), ("add_tasks", {"count": -5}), ("add_tasks", {"count": 5000}),
    ("network", {"action": "add_dead_zone", "name": "Z", "x0": "a", "y0": "a", "x1": "b",
                 "y1": "b"}),
])
def test_bad_requests_are_refused_and_change_nothing(session, command, values):
    before = session.server
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(2)
        client.sendto(msgpack.packb([1, command, values]), session.address)
        time.sleep(0.05)
        session._serve()
        kind, answer = msgpack.unpackb(client.recv(65535))
    assert kind == "reply" and answer[1] is False
    assert session.server is before and len(before.world.robots) == 1


def test_more_robots_than_parking_bays_are_refused(session):
    session.config_path = DEFAULT_CONFIG.parent / "layouts" / "small.yaml"
    with pytest.raises(RequestError, match="10 robots"):
        session._reset(robots=20)


def test_a_robot_repaired_during_a_pause_is_started_again(session, monkeypatch):
    started = []
    monkeypatch.setattr(WorldServer, "_spawn", lambda self, robot_id: started.append(robot_id))
    session._fail("R01")
    session.step()
    session._recover("R01")
    session.step()
    assert started == ["R01"]
