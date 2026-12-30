"""The simulated warehouse as a service: runs the world in real time and obeys control requests.

This process plays the physical warehouse. It has no influence on what robots decide. The dashboard
is a separate program that may start, stop or crash at any time without the robots noticing.

Requests are MessagePack datagrams ``[number, command, arguments]``, answered with
``[number, ok, message]``. A ``subscribe`` request also starts a feed of the true state.
"""

from __future__ import annotations

import itertools
import logging
import socket
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import msgpack

from backend.core.config import DEFAULT_CONFIG, load_config
from backend.core.methods import LABELS, METHODS, combine
from backend.core.types import Cell
from backend.environment.layout import StationKind
from backend.environment.people import nearest_free
from backend.simulation.faults import Fault, apply_fault
from backend.simulation.server import WorldServer
from backend.simulation.workload import make_tasks
from backend.simulation.world import WorldError
from backend.task_allocation.tasks import Task

log = logging.getLogger(__name__)
CONTROL_PORT = 9700
FEED_HZ = 10
MAX_ROBOTS = 20


class RequestError(ValueError):
    """The request cannot be carried out. The message is shown to the user."""


class Session:
    def __init__(
        self, port: int = CONTROL_PORT, config_path: Path = DEFAULT_CONFIG, robots: int = 3,
        tasks: int = 12, method: str = "P", seed: int = 1, paused: bool = False,
    ) -> None:
        self.config_path = config_path
        self.paused = paused
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("127.0.0.1", port))
        self._sock.setblocking(False)
        self.address: tuple[str, int] = self._sock.getsockname()
        self._listeners: dict[tuple[str, int], float] = {}
        self._last_feed = 0.0
        self.server: WorldServer
        self.setup: dict[str, Any] = {}
        self._count = 0
        self._commands: Mapping[str, Callable[..., str]] = {
            "start": self._start, "pause": self._pause, "reset": self._reset,
            "add_robot": self._add_robot, "add_task": self._add_task,
            "add_tasks": self._add_tasks, "block": self._block, "unblock": self._unblock,
            "obstacle": self._obstacle, "remove_obstacle": self._remove_obstacle,
            "fail_robot": self._fail, "recover_robot": self._recover, "network": self._network,
        }
        try:
            self._reset(robots=robots, tasks=tasks, method=method, seed=seed)
        except BaseException:  # also Ctrl+C: do not leave robot processes behind
            self.close()
            raise

    # -- commands ------------------------------------------------------------------------------

    def _start(self) -> str:
        self.paused = False
        return "Running"

    def _pause(self) -> str:
        self.paused = True
        return "Paused"

    def _reset(
        self, robots: int = 3, tasks: int = 12, method: str = "P", seed: int = 1
    ) -> str:
        """Throw this run away and start a new one, possibly with another method."""
        if method == "B1":
            raise RequestError("The central baseline exists only in the experiments")
        if method not in METHODS:
            raise RequestError(f"Unknown method {method}")
        if type(robots) is not int or type(tasks) is not int:
            raise RequestError("The numbers of robots and jobs must be whole numbers")
        if not 1 <= robots <= MAX_ROBOTS or not 0 <= tasks <= 300:
            raise RequestError(f"Choose 1 to {MAX_ROBOTS} robots and at most 300 jobs")
        overrides = combine(METHODS[method], {"seed": int(seed)})
        cfg = load_config(self.config_path, overrides)
        server = WorldServer(cfg, self.config_path, overrides=overrides)
        bays = len(server.world.layout.stations_of(StationKind.PARKING))
        if robots > bays:
            server.close()
            raise RequestError(f"This hall has parking for {bays} robots only")
        if hasattr(self, "server"):  # nothing can be refused any more, so the old run may go
            self.server.close()
        self.server = server
        self.setup = {"id": time.time_ns() // 1_000_000, "robots": robots, "tasks": tasks,
                      "method": method, "label": LABELS[method], "seed": seed}
        layout = self.server.world.layout
        for i, station in enumerate(layout.stations_of(StationKind.PARKING)[:robots], start=1):
            self.server.add_robot(f"R{i:02d}", station.cell)
        self.server.wait_until_connected()
        self._count = 0
        self._announce(tasks)
        return f"New run: {robots} robots, {tasks} jobs, {LABELS[method]}"

    def _add_robot(self) -> str:
        world, server = self.server.world, self.server
        if len(world.robots) >= MAX_ROBOTS:
            raise RequestError(f"The limit is {MAX_ROBOTS} robots")
        homes = set(server.homes.values())
        for station in world.layout.stations_of(StationKind.PARKING):
            if station.cell in homes:
                continue
            robot_id = f"R{len(world.robots) + 1:02d}"
            try:
                server.add_robot(robot_id, station.cell)
            except WorldError:
                continue  # something is standing there
            return f"{robot_id} joined at {station.id}"
        raise RequestError("No free parking bay")

    def _new_task(self, pickup: Cell, drop: Cell, mass: float, slack: float) -> Task:
        self._count += 1
        now = self.server.world.time
        return Task(f"T{self._count:03d}", pickup, drop, mass, now, now + slack)

    def _add_task(self, pickup: Any, drop: Any, mass: float = 10.0) -> str:
        world = self.server.world
        cells = self._cells((pickup, drop))
        for cell in cells:
            station = world.layout.station_at(cell)
            if not world.layout.is_free(cell):
                raise RequestError(f"({cell.x}, {cell.y}) is a rack or wall, not a lane")
            if world.blocked[cell]:
                raise RequestError(f"({cell.x}, {cell.y}) is blocked")
            if station and station.kind in (StationKind.CHARGER, StationKind.PARKING):
                raise RequestError(f"{station.id} is where robots park or charge")
        if cells[0] == cells[1]:
            raise RequestError("Pickup and drop must differ")
        if not 0 < mass <= self.server.cfg.robot.max_payload:
            raise RequestError(f"Mass must be up to {self.server.cfg.robot.max_payload:.0f} kg")
        task = self._new_task(cells[0], cells[1], float(mass), 180.0)
        self.server.source.add([task])
        return f"{task.id} announced"

    def _add_tasks(self, count: int) -> str:
        if type(count) is not int or not 0 <= count <= 100:
            raise RequestError("Add at most 100 jobs at once")
        self._announce(count)
        return f"{count} jobs announced"

    def _announce(self, count: int) -> None:
        layout, cfg = self.server.world.layout, self.server.cfg
        seed = cfg.seed + 1000 * self._count  # new jobs, but the same ones in every repetition
        jobs = make_tasks(layout, seed, count)
        self.server.source.add([
            self._new_task(j.pickup, j.drop, min(j.mass, cfg.robot.max_payload), j.deadline)
            for j in jobs
        ])

    def _cells(self, cells: Any) -> list[Cell]:
        return [Cell(int(x), int(y)) for x, y in cells]

    def _block(self, cells: Any) -> str:
        chosen = self._cells(cells)
        self._require_warning_time(chosen)
        self.server.world.block_cells(chosen)
        return f"{len(chosen)} cells blocked"

    def _require_warning_time(self, cells: list[Cell]) -> None:
        """Nothing may appear so close in front of a moving robot that no brake could help."""
        robot = self.server.world.too_close(cells)
        if robot is not None:
            raise RequestError(f"{robot} is too close to stop in time; try again when it has "
                               "passed")

    def _unblock(self, cells: Any = None) -> str:
        world = self.server.world
        world.unblock_cells(world.blocked_cells if cells is None else self._cells(cells))
        return "Cells cleared"

    def _obstacle(self, path: Any, speed: float = 0.6) -> str:
        """A person walking back and forth between two points, around everything in between.

        A click on a rack means the floor beside it.
        """
        world = self.server.world
        if not 0 < float(speed) <= 2.0:
            raise RequestError("People walk at up to 2 m/s")
        cells = [nearest_free(world.blocked, c) for c in self._cells(path)]
        if len(set(cells)) < 2:
            raise RequestError("Choose two different places")
        self._require_warning_time(cells[:1])
        points = [world.layout.centre(c) for c in cells]
        name = next(f"P{n}" for n in itertools.count(1) if f"P{n}" not in world.obstacles)
        self._fault("spawn_obstacle", id=name, waypoints=points, speed=float(speed))
        return f"{name} is walking"

    def _remove_obstacle(self) -> str:
        for name in list(self.server.world.obstacles):
            self.server.world.remove_obstacle(name)
        return "People left the floor"

    def _fail(self, robot: str) -> str:
        self._fault("fail_robot", robot_id=str(robot))
        return f"{robot} failed"

    def _recover(self, robot: str) -> str:
        self._fault("recover_robot", robot_id=str(robot))
        return f"{robot} is restarting"

    def _network(self, action: str, **args: Any) -> str:
        if action not in ("set_loss", "partition", "heal", "radio_off", "radio_on",
                          "add_dead_zone", "remove_dead_zone"):
            raise RequestError(f"Unknown network action {action}")
        self._fault(action, **args)
        return f"Network: {action.replace('_', ' ')}"

    def _fault(self, action: str, **args: Any) -> None:
        fault = Fault(self.server.world.time, action, args)
        apply_fault(fault, self.server.world, self.server.conditions)

    # -- service loop --------------------------------------------------------------------------

    def _serve(self) -> None:
        for _ in range(5000):
            try:
                data, sender = self._sock.recvfrom(16384)
            except BlockingIOError:
                return
            except OSError:  # Windows reports here that a listener has ended
                continue
            number: Any = None
            try:
                number, command, args = msgpack.unpackb(data)
                if command == "subscribe":
                    self._listeners[sender] = time.perf_counter()
                    continue
                if command not in self._commands:
                    raise RequestError(f"Unknown command {command}")
                answer = [number, True, self._commands[command](**args)]
            except (ValueError, TypeError, KeyError, OverflowError, TimeoutError,
                    msgpack.UnpackException) as exc:
                log.info("request refused: %r", exc)
                answer = [number, False, str(exc)]
            self._send(sender, "reply", answer)

    def _send(self, to: tuple[str, int], kind: str, content: Any) -> None:
        try:
            self._sock.sendto(msgpack.packb([kind, content]), to)
        except OSError as exc:
            log.debug("could not answer %s: %s", to, exc)

    def _feed(self) -> None:
        now = time.perf_counter()
        self._listeners = {a: t for a, t in self._listeners.items() if now - t < 5.0}
        if not self._listeners or now - self._last_feed < 1.0 / FEED_HZ:
            return
        self._last_feed = now
        content = self.truth()
        for listener in self._listeners:
            self._send(listener, "truth", content)

    def truth(self) -> dict[str, Any]:
        """What really happens in the simulated warehouse, for the digital twin and the metrics."""
        server, world = self.server, self.server.world
        first = max(0, len(world.events) - 20)
        return {
            "setup": self.setup, "time": world.time, "paused": self.paused,
            "robots": {
                r.id: [*(round(v, 3) for v in r.pose), round(r.v, 2), round(r.soc, 4), r.failed,
                       r.item, round(r.distance, 1), round(r.energy_wh, 2), r.charging,
                       server.bodies[r.id].port]
                for r in world.robots.values()
            },
            "blocked": [tuple(c) for c in sorted(world.blocked_cells)],
            "people": [[o.id, round(o.x, 2), round(o.y, 2), o.radius]
                       for o in world.obstacles.values()],
            "announced": len(server.source.announced),
            "completed": len(server.completed),
            "mean_s": round(sum(t - server.source.announced[k].released
                                for k, t in server.completed.items())
                            / max(1, len(server.completed)), 1),
            "counts": {k: world.count(k) for k in (
                "robot_collision", "rack_collision", "obstacle_collision", "near_miss")},
            "events": [[first + i, round(e.time, 2), e.kind, list(e.subjects)]
                       for i, e in enumerate(world.events[first:])],
            "loss": server.conditions.loss,
            "dead_zones": server.conditions.dead_zones,
            "radio_off": [r for r in world.robots if not server.conditions.reachable(r)],
            "late_ticks": server.late_ticks,
        }

    def step(self) -> None:
        self._serve()
        self._feed()
        if self.paused:
            self.server.idle()
        else:
            self.server.tick()

    def run(self) -> None:
        while True:
            self.step()

    def close(self) -> None:
        if hasattr(self, "server"):
            self.server.close()
        self._sock.close()
