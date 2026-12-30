"""Deterministic fleet: real agents, simulated bodies, simulated network, one process.

Agents never touch each other or the world. Each tick hands every agent its own sensor frame and
the bytes that have arrived for it, and takes back a command and bytes to send.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from backend.agents.agent import RobotAgent
from backend.agents.site_rules import SiteRules, zone_map
from backend.communication.codec import MsgType
from backend.communication.radio import Radio
from backend.core.config import Config
from backend.core.types import Cell, Pose
from backend.simulation.central import NAME as CENTRAL
from backend.simulation.central import Coordinator
from backend.simulation.faults import FaultSchedule
from backend.simulation.network import SimNetwork
from backend.simulation.trace import Trace
from backend.simulation.world import World
from backend.task_allocation.source import NAME as SOURCE
from backend.task_allocation.source import TaskSource
from backend.task_allocation.tasks import Task

OPERATOR = "OPERATOR"


class Fleet:
    def __init__(
        self, cfg: Config, faults: FaultSchedule | None = None, trace: Trace | None = None,
        make_agent: Callable[[str, Config, Pose, int], Any] = RobotAgent,
    ) -> None:
        self._make_agent = make_agent
        self.cfg = cfg
        self.world = World(cfg)
        self.network = SimNetwork(cfg.network, cfg.seed, self._position)
        self.agents: dict[str, Any] = {}
        self.faults = faults or FaultSchedule()
        self.trace = trace
        self._boots: dict[str, int] = {}
        self._homes: dict[str, Cell] = {}
        self._failed: set[str] = set()
        self.source = TaskSource(
            cfg.communication, lambda t: self.world.spawn_item(t.id, t.pickup, t.mass)
        )
        self.announced = self.source.announced
        self.completed: dict[str, float] = {}  # task -> true delivery time
        self._seen_events = 0
        self.network.join(SOURCE)
        self.network.join(OPERATOR)
        self._operator = Radio(OPERATOR, cfg.communication, 0)
        self._rules = SiteRules()
        self.coordinator: Coordinator | None = None
        if cfg.coordination.central:
            self.coordinator = Coordinator(cfg, self.world.layout)
            self.network.join(CENTRAL)
        self._substeps = cfg.simulation.physics_hz // cfg.simulation.control_hz

    def _position(self, node: str) -> tuple[float, float] | None:
        robot = self.world.robots.get(node)
        return None if robot is None else (robot.pose.x, robot.pose.y)

    def add_robot(
        self, robot_id: str, cell: Cell, theta: float = math.pi / 2, soc: float = 1.0
    ) -> Any:
        self.world.add_robot(robot_id, cell, theta, soc)
        self.network.join(robot_id)
        self._homes[robot_id] = cell
        return self._boot(robot_id)

    def _boot(self, robot_id: str) -> Any:
        """Start a fresh agent, which remembers nothing from before."""
        boot = self._boots[robot_id] = self._boots.get(robot_id, -1) + 1
        agent = self._make_agent(robot_id, self.cfg, self.world.robots[robot_id].pose, boot)
        if isinstance(agent, RobotAgent):
            agent.mission.home = self._homes[robot_id]  # part of a robot's installation
        self.agents[robot_id] = agent
        return agent

    def add_tasks(self, tasks: Iterable[Task]) -> None:
        """Hand jobs to the task source, which announces each at its release time."""
        self.source.add(tasks)

    @property
    def all_done(self) -> bool:
        return self.source.empty and len(self.completed) == len(self.announced)

    def set_rules(self, stop: bool = False, zones: Mapping[str, Iterable[Cell]] | None = None
                  ) -> None:
        """Act as the operator: emergency stop and restricted zones."""
        self._rules = SiteRules(self._rules.version + 1, stop, zone_map(zones or {}))

    def _run_site(self, now: float) -> None:
        """Send what the task source and the operator have to say."""
        for data in self.source.step(now):
            self.network.send(SOURCE, data, now)
        if self._rules.version and self._operator.due(MsgType.RULES, 2.0, now):
            self._operator.send(MsgType.RULES, self._rules.body(), now)
        if self.coordinator is not None:
            for data in self.coordinator.step(self.network.receive(CENTRAL, now), now):
                self.network.send(CENTRAL, data, now)
        for data in self._operator.drain():
            self.network.send(OPERATOR, data, now)

    def _note_deliveries(self) -> None:
        """Ground truth for the metrics: a job counts when its load really is at the drop."""
        for event in self.world.events[self._seen_events:]:
            if event.kind == "item_dropped" and event.subjects[1] in self.announced:
                self.completed[event.subjects[1]] = event.time
        self._seen_events = len(self.world.events)

    def tick(self) -> None:
        world, network = self.world, self.network
        self.faults.apply_due(world, network)
        failed = {r.id for r in world.robots.values() if r.failed}
        for robot_id in sorted(self._failed - failed):
            self._boot(robot_id)
        self._failed = failed
        now = world.time
        self._run_site(now)
        frames = world.sense()
        if self.trace is not None:
            self.trace.record(world)
        # A dead robot's radio is silent and hears nothing.
        inboxes = {node: network.receive(node, now) for node in self.agents}
        for robot_id, frame in frames.items():
            out = self.agents[robot_id].step(frame, inboxes[robot_id])
            world.apply(robot_id, out.command)
            for data in out.packets:
                network.send(robot_id, data, now)
        for _ in range(self._substeps):
            world.step()
        self._note_deliveries()

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds * self.cfg.simulation.control_hz)):
            self.tick()
