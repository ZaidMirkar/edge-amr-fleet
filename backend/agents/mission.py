"""What this robot is doing and why: tasks, charging and parking.

It gives the navigator a destination and the robot body an action. It never steers.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from backend.agents.decision_log import DecisionLog
from backend.agents.navigator import Navigator
from backend.battery_management.energy import EnergyModel
from backend.collision_avoidance.right_of_way import PeerView
from backend.communication.peers import Link
from backend.core.config import Config
from backend.core.types import Cell, SensorFrame
from backend.environment.layout import StationKind, WarehouseLayout
from backend.planning.fields import time_field
from backend.task_allocation.auction import Offer, nearest_idle, pick_task
from backend.task_allocation.tasks import Status, Task, TaskBook, pack

MAX_ATTEMPTS = 60  # control steps, so 3 s


class Phase(Enum):
    IDLE = "idle"
    TO_PICKUP = "to pickup"
    PICKING = "picking"
    TO_DROP = "to drop"
    DROPPING = "dropping"
    TO_CHARGER = "to charger"
    CHARGING = "charging"
    TO_PARKING = "to parking"


@dataclass
class PeerWork:
    """A peer's newest bids and charger wish."""

    bids: dict[str, float]
    charger: tuple[str, float] | None
    received: float


@dataclass
class Mission:
    robot_id: str
    cfg: Config
    layout: WarehouseLayout
    nav: Navigator
    log: DecisionLog
    home: Cell
    book: TaskBook = field(default_factory=TaskBook)
    work: dict[str, PeerWork] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.energy = EnergyModel(self.cfg)
        self.phase = Phase.IDLE
        self.current: str | None = None
        self.following: str | None = None     # the task after the current one
        self.charger: str | None = None
        self.ordered: str | None = None       # job assigned by a coordinator (baseline B1)
        self.bids: dict[str, float] = {}
        self.changed = False
        self.completed = 0
        self.shunned: dict[str, float] = {}   # tasks we failed at, until this time
        self._since = 0.0                     # when the current phase began
        self._arrived_at: float | None = None
        self._attempts = 0                    # control steps spent trying to load
        self._stuck_since: float | None = None
        self._next_round = 0.0
        self._soc = 1.0
        self._loaded = False                  # something is on board, perhaps from before a restart
        self._charge_rank = 1.0               # charge level when we decided to charge
        self._drop_override: Cell | None = None
        self._lost_at: dict[str, float] = {}

    # -- messages ------------------------------------------------------------------------------

    def receive(self, sender: str, body: Mapping[str, Any], now: float) -> None:
        for row in body["t"]:
            self.book.put_row(row, now)
        if "b" in body:
            wish = body["c"]
            if wish is not None and wish[0] and wish[0] not in self.layout.stations:
                raise ValueError(f"unknown charger {wish[0]!r}")
            self.work[sender] = PeerWork(
                {str(k): float(v) for k, v in body["b"]},
                None if wish is None else (str(wish[0]), float(wish[1])), now,
            )

    def body(self, now: float) -> dict[str, Any]:
        return {
            "t": [pack(t, now) for t in self.book.batch(now, self.robot_id)],
            "b": list(self.bids.items()),
            "c": (self.charger or "", self._charge_rank)  # "" means waiting for any charger
            if self.phase in (Phase.TO_CHARGER, Phase.CHARGING) else None,
        }

    # -- main step -----------------------------------------------------------------------------

    def step(
        self, frame: SensorFrame, peers: Sequence[PeerView], still: bool
    ) -> tuple[str | None, str | None]:
        """Advance the mission. Returns the action for the robot body as (action, item)."""
        now, self._soc = frame.time, frame.battery_soc
        self._loaded = frame.item is not None
        self.changed = False
        if not self.nav.tracker.path:
            return None, None  # the navigator has not placed us on the map yet
        self._sync_with_records(frame)
        self._watch_lost_owners(now, peers)
        self._emergency(now, peers)
        if now >= self._next_round:
            self._next_round = now + self.cfg.tasks.round_time
            self._bid_and_claim(now, peers)
        action = self._advance(frame, peers, still)
        self._set_goal()
        return action

    def _enter(self, phase: Phase, now: float) -> None:
        self.phase, self._since = phase, now
        self._arrived_at = self._stuck_since = None
        self._attempts = 0

    def _task(self) -> Task | None:
        return self.book.tasks.get(self.current) if self.current else None

    def _update(self, task: Task, now: float, **changes: Any) -> Task:
        new = replace(task, **changes)
        self.book.put(new, now)
        self.changed = True
        return self.book.tasks[task.id]

    # -- consistency with the shared records ---------------------------------------------------

    def _sync_with_records(self, frame: SensorFrame) -> None:
        """Drop tasks that the shared rule has given to somebody else, and pick up the thread
        after a restart if a load is still on board."""
        now = frame.time
        if frame.item is not None and self.current != frame.item:
            task = self.book.tasks.get(frame.item)
            if task is not None and task.status is not Status.DONE:
                self._update(task, now, status=Status.CARRIED, owner=self.robot_id)
                self.current, self.following = task.id, None
                self._enter(Phase.TO_DROP, now)
                self.log.add(now, "resumed", task=task.id)
        if self.following is not None:
            task = self.book.tasks[self.following]
            if task.owner != self.robot_id or task.status is not Status.ASSIGNED:
                self.following = None
        for task in self.book.owned_by(self.robot_id):
            # Assigned before a restart. The others wait for us, so we must say that we forgot.
            if task.status is Status.ASSIGNED and task.id not in (self.current, self.following):
                self._update(task, now, status=Status.OPEN, epoch=task.epoch + 1, owner="", bid=0.0)
                self.log.add(now, "task_forgotten", task=task.id)
        current = self._task()
        if current is None or frame.item == current.id:
            return
        if self.phase in (Phase.TO_PICKUP, Phase.PICKING) and (
            current.owner != self.robot_id or current.status is not Status.ASSIGNED
        ):
            self.log.add(now, "task_yielded", task=current.id, other=current.owner or "nobody")
            self._next_task(now)

    def _watch_lost_owners(self, now: float, peers: Sequence[PeerView]) -> None:
        """Offer the unstarted tasks of robots that have been silent longer than their lease."""
        lost = {p.id for p in peers if p.link is Link.LOST}
        self._lost_at = {r: self._lost_at.get(r, now) for r in lost}
        for task in self.book.with_status(Status.ASSIGNED, Status.CARRIED):
            since = self._lost_at.get(task.owner)
            if since is None or now - since < self.cfg.tasks.lease:
                continue
            if task.status is Status.ASSIGNED:
                self._update(task, now, status=Status.OPEN, epoch=task.epoch + 1, owner="", bid=0.0)
                self.log.add(now, "task_reopened", task=task.id, peer=task.owner)
            else:
                self._update(task, now, status=Status.STRANDED)
                self.log.add(now, "task_stranded", task=task.id, peer=task.owner)

    # -- auction -------------------------------------------------------------------------------

    def _travel(self, start: Cell, goal: Cell, heading: int | None = None) -> float:
        return time_field(self.cfg.warehouse, self.cfg.planning, goal).time(start, heading)

    def _here(self) -> tuple[Cell, int | None]:
        """Where we are about to be: the last cell already granted to us."""
        path = self.nav.tracker.path
        return (path[min(self.nav.limit, len(path) - 1)] if path else self.home), None

    def _commitment(self) -> tuple[float, Cell]:
        """Seconds until we are free, and where that will be."""
        here, heading = self._here()
        task, service = self._task(), self.cfg.tasks.service_time
        if task is None:
            return 0.0, here
        if self.phase in (Phase.TO_PICKUP, Phase.PICKING):
            loaded = self._travel(task.pickup, task.drop) + 2 * service
            return self._travel(here, task.pickup, heading) + loaded, task.drop
        return self._travel(here, task.drop, heading) + service, task.drop

    def _to_charger(self, cell: Cell) -> float:
        chargers = self.layout.stations_of(StationKind.CHARGER)
        return min((self._travel(cell, c.cell) for c in chargers), default=0.0)

    def _affordable(self, task: Task, wait: float, start: Cell) -> bool:
        """Can we finish our work, do this task, and still reach a charger with the reserve?"""
        empty = wait + self._travel(start, task.pickup) + self.cfg.tasks.service_time
        loaded = self._travel(task.pickup, task.drop) + self.cfg.tasks.service_time
        need = (self.energy.trip(empty, 0.0) + self.energy.trip(loaded, task.mass)
                + self.energy.trip(self._to_charger(task.drop), 0.0))
        return self.energy.can_afford(self._soc, need, self.cfg.tasks.reserve_soc)

    def _available(self) -> bool:
        """Free for one more task."""
        if self.phase in (Phase.TO_CHARGER, Phase.CHARGING):
            return self.phase is Phase.CHARGING and self._soc >= self.cfg.tasks.useful_soc
        if self.current is None:
            return not self._loaded
        return self.cfg.tasks.auction and self.following is None and self.phase in (
            Phase.TO_DROP, Phase.DROPPING
        )

    def _bid_and_claim(self, now: float, peers: Sequence[PeerView]) -> None:
        self.bids = {}
        self.shunned = {k: t for k, t in self.shunned.items() if t > now}
        if not self._available():
            return
        tasks = [t for t in self.book.with_status(Status.OPEN) if t.id not in self.shunned]
        if not tasks:
            return
        wait, start = self._commitment()
        if self.cfg.coordination.central:
            offer = self._ordered_offer(tasks, wait, start)
        elif self.cfg.tasks.auction:
            offer = self._auction(now, peers, tasks, wait, start)
        else:
            offer = self._nearest(peers, [t for t in tasks if self._affordable(t, wait, start)])
        if offer is None:
            return
        task = self._update(
            offer.task, now, status=Status.ASSIGNED, owner=self.robot_id,
            bid=round(offer.completion, 2),
        )
        if task.owner != self.robot_id:
            return
        self.bids = {}
        rivals = sum(task.id in w.bids for w in self.work.values())
        rule = "task_won" if rivals else "task_unrivalled"
        if not self.cfg.tasks.auction:
            rule = "task_nearest"
        self.log.add(now, rule, task=task.id, eta=offer.completion, rivals=rivals)
        if self.current is None:
            self.current = task.id
            self.charger = None
            self._enter(Phase.TO_PICKUP, now)
        else:
            self.following = task.id

    def free_at(self) -> tuple[float, int, int] | None:
        """For a coordinator: when and where we can start another job, or None if we cannot."""
        if not self.nav.tracker.path or not self._available():
            return None
        wait, cell = self._commitment()
        return round(wait, 1), cell.x, cell.y

    def _ordered_offer(self, tasks: Sequence[Task], wait: float, start: Cell) -> Offer | None:
        ordered, self.ordered = self.ordered, None
        for task in tasks:
            if task.id == ordered and self._affordable(task, wait, start):
                loaded = self._travel(task.pickup, task.drop) + 2 * self.cfg.tasks.service_time
                return Offer(task, wait + self._travel(start, task.pickup) + loaded, 0.0)
        return None

    def _auction(
        self, now: float, peers: Sequence[PeerView], tasks: Sequence[Task], wait: float,
        start: Cell,
    ) -> Offer | None:
        cfg, service = self.cfg.tasks, self.cfg.tasks.service_time
        offers = []
        crowding = self.nav.crowding(now) if self.cfg.coordination.congestion else {}
        for task in tasks:
            if not self._affordable(task, wait, start):
                continue
            approach = wait + self._travel(start, task.pickup)
            zone = self.layout.zone_at(task.pickup)
            approach += cfg.crowding_seconds * (crowding.get(zone.id if zone else "", 1.0) - 1.0)
            loaded = self._travel(task.pickup, task.drop) + 2 * service
            done = approach + loaded
            # Prefer short empty trips, but let old and urgent tasks move forward in the queue.
            rank = approach - cfg.age_weight * (now - task.released)
            rank -= cfg.late_weight * max(0.0, now + done - task.deadline)
            offers.append(Offer(task, done, rank))
        offers.sort(key=lambda o: (o.rank, o.task.id))
        offers = offers[:cfg.max_bids]
        self.bids = {o.task.id: round(o.completion, 2) for o in offers}
        ready = [o for o in offers if now - self.book.first_seen[o.task.id] >= cfg.bid_window]
        alive = {p.id for p in peers if p.link is not Link.LOST}
        rivals = {
            r: w.bids for r, w in self.work.items() if r in alive and now - w.received < 1.5
        }
        return pick_task(ready, rivals, self.robot_id)

    def _nearest(self, peers: Sequence[PeerView], tasks: Sequence[Task]) -> Offer | None:
        places = {p.id: self.layout.cell_at(*p.pose[:2]) for p in peers if p.link is not Link.LOST}
        busy = {t.owner for t in self.book.with_status(Status.ASSIGNED, Status.CARRIED)}
        idle = [p.id for p in peers
                if p.id in places and p.id not in busy and p.available] + [self.robot_id]
        places[self.robot_id] = self._here()[0]
        task = nearest_idle(
            tasks, idle, lambda r, t: self._travel(places[r], t.pickup), self.robot_id
        )
        if task is None:
            return None
        done = (self._travel(places[self.robot_id], task.pickup)
                + self._travel(task.pickup, task.drop) + 2 * self.cfg.tasks.service_time)
        return Offer(task, done, 0.0)

    @property
    def available(self) -> bool:
        """Published so that others know whether we compete for tasks."""
        return self.current is None and self._available()

    # -- battery -------------------------------------------------------------------------------

    def _emergency(self, now: float, peers: Sequence[PeerView]) -> None:
        """Give up unstarted work if the battery would no longer reach a charger comfortably."""
        if self.phase in (Phase.TO_CHARGER, Phase.CHARGING, Phase.PICKING):
            return
        here, _ = self._here()
        needed = self.energy.trip(self._to_charger(here), 0.0)
        if self.energy.can_afford(self._soc, needed, self.cfg.tasks.emergency_soc):
            return
        carrying = self.phase in (Phase.TO_DROP, Phase.DROPPING)
        if carrying:
            return  # the load was accepted with enough energy to deliver it first
        self._release_all(now)
        self._go_charging(now, peers, "charge_emergency")

    def _release_all(self, now: float) -> None:
        for name in (self.current, self.following):
            task = self.book.tasks.get(name) if name else None
            if task is not None and task.owner == self.robot_id and (
                task.status is Status.ASSIGNED
            ):
                self._update(task, now, status=Status.OPEN, epoch=task.epoch + 1, owner="", bid=0.0)
                self.shunned[task.id] = now + 30.0
        self.current = self.following = None

    def _go_charging(self, now: float, peers: Sequence[PeerView], rule: str) -> None:
        # Fixed for the whole trip. With the changing level, two robots would keep overtaking each
        # other in the ranking and swap chargers on the way.
        self._charge_rank = round(self._soc, 3)
        self.charger = self._choose_charger(now, peers)
        self.changed = True
        self._enter(Phase.TO_CHARGER, now)
        self.log.add(now, rule, soc=100 * self._soc, charger=self.charger or "a free charger")

    def _choose_charger(self, now: float, peers: Sequence[PeerView]) -> str | None:
        """Nearest charger not wanted by a robot with a stronger case (lower charge)."""
        taken = self._chargers_taken(now, peers)
        here, _ = self._here()
        closed = self.nav.closed_cells()
        options = [
            (self._travel(here, s.cell), s.id) for s in self.layout.stations_of(StationKind.CHARGER)
            if s.id not in taken and (s.cell not in closed or s.cell == here)
        ]
        return min(options)[1] if options else None

    def _chargers_taken(self, now: float, peers: Sequence[PeerView]) -> set[str]:
        taken = set()
        for peer in peers:
            wish = self.work[peer.id].charger if peer.id in self.work else None
            if wish is None or peer.link is Link.LOST:
                continue
            charger, rank = wish
            if not charger:
                continue
            there = self.layout.stations[charger].cell == self.layout.cell_at(*peer.pose[:2])
            if there or self.phase is not Phase.CHARGING and (rank, peer.id) < (
                self._charge_rank, self.robot_id
            ):
                taken.add(charger)
        return taken

    # -- phases --------------------------------------------------------------------------------

    def _next_task(self, now: float) -> None:
        self.current, self.following = self.following, None
        self._drop_override = None
        self._enter(Phase.TO_PICKUP if self.current else Phase.IDLE, now)

    def _advance(
        self, frame: SensorFrame, peers: Sequence[PeerView], still: bool
    ) -> tuple[str | None, str | None]:
        now, cfg = frame.time, self.cfg.tasks
        task = self._task()
        # We may have changed plans since the navigator was last told where to go.
        arrived = self.nav.arrived and still and self.nav.goal == self._destination()
        if arrived and self._arrived_at is None:
            self._arrived_at = now
        served = self._arrived_at is not None and now - self._arrived_at >= cfg.service_time
        self._stuck_since = (self._stuck_since or now) if self.nav.unreachable else None
        stuck = self._stuck_since is not None and now - self._stuck_since > cfg.give_up_time

        if self.phase is Phase.IDLE:
            if self._soc < cfg.charge_soc or self._cannot_afford_anything(now):
                self._go_charging(now, peers, "charge_low")
            elif now - self._since > cfg.park_after and self._here()[0] != self.home:
                self._enter(Phase.TO_PARKING, now)
        elif self.phase is Phase.TO_PARKING:
            if self._soc < cfg.charge_soc or arrived:
                self._enter(Phase.IDLE, now)
        elif self.phase is Phase.TO_PICKUP and task is not None:
            if arrived:
                self._enter(Phase.PICKING, now)
                self._arrived_at = now
            elif stuck:
                self.log.add(now, "task_unreachable", task=task.id)
                self._release_all(now)
                self._enter(Phase.IDLE, now)
        elif self.phase is Phase.PICKING and task is not None:
            if frame.item == task.id:
                self._update(task, now, status=Status.CARRIED, owner=self.robot_id)
                self._enter(Phase.TO_DROP, now)
            elif self._attempts > MAX_ATTEMPTS:
                self._update(task, now, status=Status.STRANDED)
                self.log.add(now, "load_missing", task=task.id)
                self._next_task(now)
            elif served:
                self._attempts += 1
                return "pick", task.id
        elif self.phase is Phase.TO_DROP and task is not None:
            if arrived:
                self._enter(Phase.DROPPING, now)
                self._arrived_at = now
            elif stuck:
                self._divert(task, now)
        elif self.phase is Phase.DROPPING and task is not None:
            if frame.item is None:
                self._update(task, now, status=Status.DONE)
                self.completed += 1
                self._next_task(now)
            elif served:
                return "drop", None
        elif self.phase is Phase.TO_CHARGER:
            if self.charger is None or self.charger in self._chargers_taken(now, peers):
                before, self.charger = self.charger, self._choose_charger(now, peers)
                self.changed = self.changed or before != self.charger
            elif arrived:
                self._enter(Phase.CHARGING, now)
        elif self.phase is Phase.CHARGING:
            taken = self._occupied_by(peers)
            heard = {p.id for p in peers if p.link is not Link.LOST}
            queue = any(r in heard and w.charger is not None and w.charger[0] not in taken
                        for r, w in self.work.items())
            target = cfg.useful_soc if queue else cfg.full_soc
            if self._soc >= target:
                self.charger = None
                self.log.add(now, "charge_done", soc=100 * self._soc)
                self._enter(Phase.IDLE, now)
            elif not frame.charging:
                return "charge", None
        return None, None

    def _occupied_by(self, peers: Sequence[PeerView]) -> set[str]:
        """Chargers with a robot on them."""
        out = {self.charger or ""}
        for peer in peers:
            station = self.layout.station_at(self.layout.cell_at(*peer.pose[:2]))
            if station is not None:
                out.add(station.id)
        return out

    def _cannot_afford_anything(self, now: float) -> bool:
        """Open tasks exist, but the battery allows none of them."""
        tasks = self.book.with_status(Status.OPEN)
        here, _ = self._here()
        return bool(tasks) and self._soc < self.cfg.tasks.useful_soc and not any(
            self._affordable(t, 0.0, here) for t in tasks
        )

    def _divert(self, task: Task, now: float) -> None:
        """The drop is blocked: use the nearest other one of the same kind."""
        station = self.layout.station_at(task.drop)
        closed = self.nav.closed_cells()
        here, _ = self._here()
        tried = self._drop_override or task.drop
        others = [
            (self._travel(here, s.cell), s.cell, s.id)
            for s in (self.layout.stations_of(station.kind) if station else [])
            if s.cell not in closed and s.cell != tried
        ]
        if others:
            _, self._drop_override, name = min(others)
            self.log.add(now, "drop_diverted", task=task.id, station=name)
        self._stuck_since = now

    def _destination(self) -> Cell | None:
        """Where the current phase wants us to be. None if it does not matter."""
        task = self._task()
        if self.phase in (Phase.TO_PICKUP, Phase.PICKING) and task is not None:
            return task.pickup
        if self.phase in (Phase.TO_DROP, Phase.DROPPING) and task is not None:
            return self._drop_override or task.drop
        if self.phase in (Phase.TO_CHARGER, Phase.CHARGING) and self.charger is not None:
            return self.layout.stations[self.charger].cell
        if self.phase in (Phase.TO_CHARGER, Phase.TO_PARKING):
            return self.home  # without a free charger, wait here instead of blocking a lane
        return None

    def _set_goal(self) -> None:
        goal, stay = self._destination(), self.cfg.tasks.service_time + 1.0
        if goal is None and not self.nav.arrived:
            goal = self.nav.goal  # idle: finish the drive first, so we do not stop in a lane
        if self.phase in (Phase.TO_CHARGER, Phase.CHARGING, Phase.TO_PARKING):
            stay = 60.0
        urgency = 0
        if self.phase in (Phase.TO_DROP, Phase.DROPPING):
            urgency = 1
        if self.phase is Phase.TO_CHARGER and self._soc < self.cfg.tasks.charge_soc:
            urgency = 2
        self.nav.set_goal(goal, stay, urgency)
