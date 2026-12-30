"""Real-time world for a distributed fleet: one operating-system process per robot.

The server plays the part of the robots' bodies. It sends each agent process its sensor frames and
obeys its wheel commands. Robot-to-robot packets do NOT pass through here: they go directly between
the agent processes over UDP. The server only tells each agent process what radio conditions to
imitate, since loopback networking on one computer never loses packets.
"""

from __future__ import annotations

import json
import logging
import math
import os
import socket
import subprocess
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import msgpack

from backend.core.config import DEFAULT_CONFIG, Config
from backend.core.types import ActuatorCommand, Cell
from backend.hal.remote import pack_frame, unpack_command
from backend.simulation.faults import FaultSchedule
from backend.simulation.network import SimNetwork
from backend.simulation.world import World, WorldError
from backend.task_allocation.source import NAME as SOURCE
from backend.task_allocation.source import TaskSource

log = logging.getLogger(__name__)
WATCHDOG = 0.25  # a robot stops if its agent has been silent this long


@dataclass
class Body:
    address: tuple[str, int] | None = None
    heard: float = 0.0
    port: int = 0
    process: subprocess.Popen[bytes] | None = None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


class WorldServer:
    def __init__(
        self, cfg: Config, config_path: Path = DEFAULT_CONFIG,
        observer: tuple[str, int] | None = None, faults: FaultSchedule | None = None,
        overrides: Mapping[str, Any] | None = None,
    ) -> None:
        self.overrides = dict(overrides or {})  # must be those that produced ``cfg``
        self.cfg, self.observer = cfg, observer
        self.config_path = Path(config_path).resolve()  # agents start in another folder
        self.world = World(cfg)
        self.conditions = SimNetwork(cfg.network, cfg.seed, self._position)
        self.faults = faults or FaultSchedule()
        self.bodies: dict[str, Body] = {}
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.setblocking(False)
        self._source_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.port: int = self._sock.getsockname()[1]
        self.source = TaskSource(
            cfg.communication, lambda t: self.world.spawn_item(t.id, t.pickup, t.mass),
            boot=time.time_ns() // 1_000_000,
        )
        self.completed: dict[str, float] = {}
        self._seen_events = 0
        self.homes: dict[str, Cell] = {}
        self._failed: set[str] = set()
        self._period = 1.0 / cfg.simulation.control_hz
        self._substeps = cfg.simulation.physics_hz // cfg.simulation.control_hz
        self._next = time.perf_counter()
        self.late_ticks = 0

    def _position(self, node: str) -> tuple[float, float] | None:
        robot = self.world.robots.get(node)
        return None if robot is None else (robot.pose.x, robot.pose.y)

    # -- processes -----------------------------------------------------------------------------

    def add_robot(
        self, robot_id: str, cell: Cell, theta: float = math.pi / 2, soc: float = 1.0
    ) -> None:
        self.world.add_robot(robot_id, cell, theta, soc)
        self.conditions.join(robot_id)
        port, taken = free_port(), {b.port for b in self.bodies.values()}
        while port in taken:  # given to a robot that has not opened it yet
            port = free_port()
        self.bodies[robot_id] = Body(port=port)
        self.homes[robot_id] = cell
        self._spawn(robot_id)

    def _spawn(self, robot_id: str) -> None:
        body = self.bodies[robot_id]
        command = [
            sys.executable, "-m", "backend.agents.node", "--id", robot_id,
            "--listen", f"127.0.0.1:{body.port}", "--driver", f"127.0.0.1:{self.port}",
            "--config", str(self.config_path), "--give-up", "10",
            "--set", json.dumps(self.overrides), "--home", "{},{}".format(*self.homes[robot_id]),
        ]
        for other, peer in self.bodies.items():
            if other != robot_id:
                command += ["--peer", f"{other}=127.0.0.1:{peer.port}"]
        if self.observer is not None:
            command += ["--peer", f"observer={self.observer[0]}:{self.observer[1]}"]
        env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
        root = Path(__file__).resolve().parents[2]
        body.process = subprocess.Popen(command, cwd=root, env=env)

    def kill_process(self, robot_id: str) -> None:
        """Kill the agent's process, as a crash of its computer would."""
        process = self.bodies[robot_id].process
        if process is not None:
            process.kill()
            process.wait()

    def close(self) -> None:
        for body in self.bodies.values():
            if body.process is not None and body.process.poll() is None:
                body.process.terminate()
        for body in self.bodies.values():
            if body.process is not None:
                try:
                    body.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    body.process.kill()
                    body.process.wait()
        self._sock.close()
        self._source_sock.close()

    # -- running -------------------------------------------------------------------------------

    def wait_until_connected(self, timeout: float = 20.0) -> None:
        deadline = time.perf_counter() + timeout
        greeted = 0.0
        while any(b.address is None for b in self.bodies.values()):
            self._receive()
            now = time.perf_counter()
            if now - greeted > 0.5:  # or the first ones give up while the last ones still start
                self._greet()
                greeted = now
            if now > deadline:
                missing = [r for r, b in self.bodies.items() if b.address is None]
                raise TimeoutError(f"agent processes did not start: {missing}")
            time.sleep(0.02)
        self._next = time.perf_counter()

    def _receive(self) -> None:
        for _ in range(5000):
            try:
                data, address = self._sock.recvfrom(2048)
            except BlockingIOError:
                return
            except OSError:  # Windows reports here that an agent we wrote to has ended
                continue
            try:
                robot_id, command, stop = unpack_command(data)
            except (ValueError, TypeError, msgpack.UnpackException):
                log.warning("ignored a malformed command from %s", address)
                continue
            body = self.bodies.get(robot_id)
            if body is None:
                continue
            try:
                self.world.apply(robot_id, ActuatorCommand() if stop else command)
            except (WorldError, TypeError) as exc:  # the watchdog stops the robot if this goes on
                log.warning("ignored an impossible command for %s: %s", robot_id, exc)
                continue
            body.address, body.heard = address, time.perf_counter()

    def _send_frame(self, robot_id: str, frame: bytes | None) -> None:
        body = self.bodies[robot_id]
        if body.address is None:
            return
        cut = [o for o in self.bodies if o != robot_id
               and not self.conditions.connected(robot_id, o)]
        if not self.conditions.reachable(robot_id):
            cut += [SOURCE, "OPERATOR"]  # a dead radio cannot reach the operator either
        pose = self.world.robots[robot_id].pose
        try:
            self._sock.sendto(
                msgpack.packb([tuple(pose), self.conditions.loss, cut, frame]), body.address
            )
        except OSError as exc:
            log.debug("frame for %s not sent: %s", robot_id, exc)

    def _follow_failures(self) -> None:
        """A failed robot loses its computer. Once repaired, it starts with an empty memory."""
        failed = {r.id for r in self.world.robots.values() if r.failed}
        for robot_id in failed - self._failed:
            self.kill_process(robot_id)
            self.bodies[robot_id].address = None
        for robot_id in self._failed - failed:
            self._spawn(robot_id)
        self._failed = failed

    def _announce_jobs(self) -> None:
        for data in self.source.step(self.world.time):
            for robot_id, body in self.bodies.items():
                if not self.world.robots[robot_id].failed and self.conditions.reachable(robot_id):
                    try:
                        self._source_sock.sendto(data, ("127.0.0.1", body.port))
                    except OSError as exc:
                        log.debug("job announcement not sent: %s", exc)

    def _greet(self) -> None:
        """Tell the agents that we are here, although there is nothing to sense."""
        for robot_id in self.bodies:
            if not self.world.robots[robot_id].failed:
                self._send_frame(robot_id, None)

    def idle(self) -> None:
        """Paused: time stands still. Only tell the agents that we are still here."""
        self._follow_failures()
        self._greet()
        self._receive()
        time.sleep(0.1)
        self._next = time.perf_counter()

    def tick(self) -> None:
        """One control period: send frames, wait for real time to pass, move the robots."""
        self.faults.apply_due(self.world, self.conditions)
        self._follow_failures()
        for robot_id, frame in self.world.sense().items():
            self._send_frame(robot_id, pack_frame(frame))
        self._announce_jobs()
        self._next += self._period
        delay = self._next - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        else:
            self.late_ticks += 1
            if delay < -1.0:
                self._next = time.perf_counter()  # do not try to catch up after a long pause
        self._receive()
        now = time.perf_counter()
        for robot_id, body in self.bodies.items():
            if now - body.heard > WATCHDOG:
                self.world.apply(robot_id, ActuatorCommand())
        for _ in range(self._substeps):
            self.world.step()
        for event in self.world.events[self._seen_events:]:
            if event.kind == "item_dropped" and event.subjects[1] in self.source.announced:
                self.completed[event.subjects[1]] = event.time
        self._seen_events = len(self.world.events)

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds * self.cfg.simulation.control_hz)):
            self.tick()
