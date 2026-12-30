"""Strong baseline B1: one coordinator with full information decides for everybody.

It assigns the jobs and plans all routes one after another against each other's reservations
(prioritized planning). Robots keep their own safety shield, cell claims and deadlock recovery, so a
comparison with the proposed method isolates one question: what is gained or lost by letting the
robots decide themselves?

Used only as a baseline. If this node falls silent, the robots get no more jobs or routes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.communication.codec import MsgType, Packet
from backend.communication.peers import Link
from backend.communication.radio import Radio
from backend.core.config import Config
from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout
from backend.planning.costs import CostModel, LaneRules
from backend.planning.fields import time_field
from backend.planning.reservations import FOREVER, ReservationTable
from backend.planning.sipp import Plan, schedule, sipp
from backend.task_allocation.tasks import Status, TaskBook

NAME = "CENTRAL"


@dataclass
class Unit:
    """What the coordinator knows about one robot."""

    body: dict[str, Any]
    route: tuple[Cell, ...] = ()          # as ordered last time
    goal: Cell | None = None


@dataclass
class Coordinator:
    cfg: Config
    layout: WarehouseLayout
    units: dict[str, Unit] = field(default_factory=dict)
    book: TaskBook = field(default_factory=TaskBook)
    hazards: dict[Cell, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.radio = Radio(NAME, self.cfg.communication, 0)
        self.rules = LaneRules(self.layout)
        self._next = 0.0
        self._seen_goals: dict[str, Any] = {}
        self._channels: dict[str, Radio] = {}

    def step(self, inbox: list[bytes], now: float) -> list[bytes]:
        for packet in self.radio.receive(inbox, now):
            self._learn(packet, now)
        self.radio.peers.refresh(now)
        goals = {r: (u.body["g"], u.body["a"]) for r, u in self.units.items()}
        if now >= self._next or goals != self._seen_goals:  # at once if somebody needs a route
            self._next, self._seen_goals = now + 0.5, goals
            jobs = self._assign()
            routes = self._plan(now)
            for robot in sorted(routes.keys() | jobs.keys()):
                cells, enter = routes.get(robot, ((), ()))
                # One channel per robot. With a common numbering, orders for several robots that
                # overtake each other on the way would be rejected as outdated.
                channel = self._channels.setdefault(
                    robot, Radio(f"{NAME}:{robot}", self.cfg.communication, 0)
                )
                channel.send(MsgType.PLAN, {
                    "to": robot, "r": [tuple(c) for c in cells],
                    "t": [round(t - now, 2) for t in enter], "j": jobs.get(robot),
                }, now)
        return [data for channel in self._channels.values() for data in channel.drain()]

    def _learn(self, packet: Packet, now: float) -> None:
        if packet.type is MsgType.STATE:
            self.units.setdefault(packet.sender, Unit(packet.body)).body = packet.body
        elif packet.type is MsgType.TASKS:
            for row in packet.body["t"]:
                self.book.put_row(row, now)
        elif packet.type is MsgType.HAZARD:
            for x, y in packet.body["b"]:
                self.hazards[Cell(x, y)] = now
            for x, y in packet.body["c"]:
                self.hazards.pop(Cell(x, y), None)

    def _alive(self, robot: str) -> bool:
        return self.radio.peers.peers[robot].link is not Link.LOST

    def _assign(self) -> dict[str, str]:
        """Repeatedly give the pair with the shortest empty trip, looking at the whole fleet."""
        jobs = self.book.with_status(Status.OPEN)
        free = {}
        for robot, unit in self.units.items():
            if self._alive(robot) and unit.body["f"] is not None:
                wait, x, y = unit.body["f"]
                free[robot] = (wait, Cell(x, y))
        pairs = sorted(
            (wait + time_field(self.cfg.warehouse, self.cfg.planning, t.pickup).time(cell),
             t.id, robot)
            for robot, (wait, cell) in free.items() for t in jobs
        )
        out: dict[str, str] = {}
        for _, job, robot in pairs:
            if robot not in out and job not in out.values():
                out[robot] = job
        return out

    def _plan(self, now: float) -> dict[str, tuple[tuple[Cell, ...], tuple[float, ...]]]:
        """Routes for all robots that have somewhere to go, most urgent first."""
        closed = {c for c, t in self.hazards.items() if now - t < 10.0}
        table = ReservationTable()
        active = []
        for robot, unit in sorted(self.units.items()):
            held = [tuple(map(int, c[0].split(","))) for c in unit.body["c"]
                    if c[3] and "," in c[0]]
            if not self._alive(robot):
                closed |= {Cell(*c) for c in held}
                continue
            moving = unit.body["g"] is not None and not unit.body["pk"]
            for c in held:
                table.add(Cell(*c), now - 1, now + 2.5 if moving else FOREVER, robot)
            if moving:
                active.append((-unit.body["u"], robot))
        out = {}
        for _, robot in sorted(active):
            unit = self.units[robot]
            x, y, facing, delay = unit.body["an"]
            start, goal = Cell(x, y), Cell(*unit.body["g"])
            others = table.without(robot)
            model = CostModel(self.layout, self.cfg.planning, self.rules, closed - {start, goal})
            field_ = time_field(self.cfg.warehouse, self.cfg.planning, goal)
            t0, stay = now + delay, self.cfg.tasks.service_time + 1.0
            plan = sipp(model, others, start, goal, t0, facing, heuristic=field_.time, stay=stay)
            kept = self._keep(unit, model, others, start, goal, t0, facing)
            if kept is not None and (
                plan is None or kept.cost <= plan.cost + self.cfg.coordination.switch_gain
            ):
                plan = kept
            if plan is None:  # somebody stands in the way for now; route without times
                plan = sipp(model, ReservationTable(), start, goal, t0, facing,
                            heuristic=field_.time)
            if plan is None:
                continue
            unit.route, unit.goal = plan.cells, goal
            for cell, begin, end in plan.occupancy(stay):
                table.add(cell, begin - 0.2, end + 0.5, robot)
            out[robot] = (plan.cells, plan.enter)
        return out

    def _keep(
        self, unit: Unit, model: CostModel, table: ReservationTable, start: Cell, goal: Cell,
        t0: float, facing: int | None,
    ) -> Plan | None:
        """The previous route with new times, so that routes do not flip back and forth."""
        if unit.goal != goal or start not in unit.route:
            return None
        rest = unit.route[unit.route.index(start):]
        if any(not model.passable(c) for c in rest):
            return None
        return schedule(model, table, rest, t0, facing)
