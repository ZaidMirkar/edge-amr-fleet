"""Gets one robot to its goal among others: route choice, right-of-way and deadlock recovery.

It decides from the robot's own estimate, its lidar and the peers' messages. It outputs how far
along the path the robot may drive and how fast.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from backend.agents.decision_log import DecisionLog
from backend.agents.site_rules import SiteRules
from backend.agents.tracking import BRAKE_USE, PathTracker
from backend.collision_avoidance.right_of_way import (
    EXCLUSIVE,
    FAR,
    NORTHBOUND,
    SOUTHBOUND,
    ClaimBook,
    PeerView,
    Want,
    cell_key,
    key_cell,
    outranks,
)
from backend.communication.peers import Link
from backend.core.config import Config
from backend.core.geometry import disc_cell_clearance
from backend.core.types import Cell, Pose
from backend.deadlock_detection.wait_graph import DeadlockMonitor, choose_victim
from backend.environment.layout import WarehouseLayout, ZoneKind
from backend.learning.policy import Situation, crowding_factor, rank_bonus, switch_factor
from backend.planning.astar import astar
from backend.planning.costs import CostModel, LaneRules, direction
from backend.planning.dstar_lite import INF, DStarLite
from backend.planning.reservations import FOREVER, ReservationTable
from backend.planning.sipp import Plan, schedule, sipp

BAY_APRON = 2             # cells in front of a bay where nobody waits for it
RELEASE_CLEARANCE = 0.05  # a cell is given back once our body is this far out of it
PAD_BEFORE, PAD_AFTER = 0.5, 0.8  # seconds added around peers' announced times


@dataclass
class PeerIntent:
    """A peer's announced path, converted to our own clock."""

    priority: int
    slots: list[tuple[Cell, float, float]]
    received: float


@dataclass
class Ghost:
    """A robot that went silent. It may have failed there or still be creeping around."""

    cell: Cell
    last_heard: float
    located: bool = False  # lidar shows something standing there
    gone: bool = False     # lidar shows the place is empty


@dataclass
class Navigator:
    robot_id: str
    boot: int
    cfg: Config
    layout: WarehouseLayout
    tracker: PathTracker
    log: DecisionLog
    goal: Cell | None = None
    stay: float = 5.0
    urgency: int = 0
    intents: dict[str, PeerIntent] = field(default_factory=dict)
    ghosts: dict[str, Ghost] = field(default_factory=dict)
    hazards: dict[Cell, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.rules = LaneRules(self.layout)
        self.rules_of_site = SiteRules()   # restricted zones
        self.book = ClaimBook(
            self.robot_id, self.boot, may_fall=self.cfg.coordination.central,
            # Robots at both ends of an aisle must hear each other's claims before they enter.
            far=max(FAR, (self.cfg.warehouse.rack_depth + 6) * self.layout.cell_size),
        )
        self.monitor = DeadlockMonitor(self.robot_id, self.cfg.coordination.deadlock_confirm)
        self.order: tuple[list[Cell], list[float]] | None = None  # from a coordinator (B1)
        self.situation = Situation(0, 0, 0)  # for the learned policy only
        self.distances: DStarLite | None = None
        self.enter: list[float] = []       # planned entry time per path cell
        self.limit = 0
        self.cannot_yield_until = -1.0
        self.refuge_until: float | None = None
        self.unreachable = False
        self.reroutes = self.deadlocks = self.retreats = 0
        self.rerouted_at = -10.0
        self.deadlock_time = 0.0           # total seconds from detection to moving again
        self._deadlock_since: float | None = None
        self._next_look = 0.0
        self._progress = (0.0, -1, 0)
        self._path_id = 0
        self._yield_cost: dict[tuple[int, str], float] = {}
        self._announced: tuple[str, str] | None = None
        self._started: float | None = None
        self._blocked: set[Cell] = set()
        self._reserved = ReservationTable()          # as used by the latest timing decision
        self._yielding: tuple[str, ...] = ()         # peers our plan is letting go first
        self._yielding_since: float | None = None

    # -- goal ----------------------------------------------------------------------------------

    def set_goal(self, goal: Cell | None, stay: float = 5.0, urgency: int = 0) -> None:
        self.stay, self.urgency = stay, urgency
        if goal != self.goal:
            self.goal = goal
            self.unreachable = False
            self.refuge_until = None
            self.distances = None
            self._next_look = 0.0

    @property
    def arrived(self) -> bool:
        """At the goal and standing still."""
        path = self.tracker.path
        return bool(path) and self.tracker.done and path[-1] == self.goal

    @property
    def waiting(self) -> bool:
        """Something we want to enter is not available, or our plan lets somebody go first."""
        return self.book.blocked_resource is not None or self._yielding_since is not None

    def look_again(self, now: float) -> None:
        """Reconsider the route soon, but not more than twice a second."""
        latest = self._next_look - self.cfg.coordination.reconsider_every
        self._next_look = min(self._next_look, max(now, latest + 0.5))

    # -- main step -----------------------------------------------------------------------------

    def step(
        self, now: float, pose: Pose, v: float, peers: Sequence[PeerView], blocked: set[Cell]
    ) -> tuple[int, float]:
        """Returns the furthest path index we may drive to, and a speed cap."""
        if self._started is None:
            self._started = now
            self.tracker.set_path([self.layout.cell_at(pose.x, pose.y)])
            self.enter = [now]
        self._blocked = blocked
        if self.cfg.learning.enabled:
            self.situation = Situation(
                sum(self.robot_id in p.waiting_on for p in peers),
                sum(math.hypot(p.pose[0] - pose.x, p.pose[1] - pose.y) < 4.0 for p in peers),
                len(self.tracker.path) - self.tracker.index - 1,
            )
        self._choose_route(now, pose, v, peers)
        occupied = self._occupied(pose)
        listening = now - self._started < self.cfg.coordination.boot_wait
        needs = [] if listening else self._needs(now, pose, v)
        self._note_yielding(now, bool(needs) or listening)
        i = self.tracker.index
        keep = {cell_key(c) for c in occupied}
        keep |= {cell_key(c) for c in self.tracker.path[i + 1: self._committed(pose, v) + 1]}
        self.book.settle([w for _, w in needs], keep, peers, self._touches)
        self.book.update(
            now, pose, occupied, self._aisles(occupied, pose), [w for _, w in needs], peers,
            self._score,
        )
        self.limit = self.tracker.index
        for index, want in needs:
            if not self.book.holds(want.resource):
                self.limit = max(self.tracker.index, index - 1)
                break
            self.limit = index
        self._explain_priority(now, peers)
        self._recover(now, pose, peers)
        return self.limit, self._speed_cap(now, pose, peers)

    def _occupied(self, pose: Pose) -> list[Cell]:
        """Cells touched by our body, plus a small release margin."""
        size, here = self.layout.cell_size, self.layout.cell_at(pose.x, pose.y)
        cells = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                cell = Cell(here.x + dx, here.y + dy)
                gap = disc_cell_clearance(pose.x, pose.y, self.cfg.robot.radius, *cell, size)
                if gap < RELEASE_CLEARANCE and self.layout.is_free(cell):
                    cells.append(cell)
        path = self.tracker.path
        near = set(path[max(0, self.tracker.index - 1): self.tracker.index + 2])
        # The margin around a cell centre can graze cells we never drive into. Keep only cells
        # that we are really in or that lie on our path.
        return [c for c in cells if c == here or c in near]

    def _touches(self, pose: Pose, resource: str) -> bool:
        cell = key_cell(resource)
        return cell is not None and disc_cell_clearance(
            pose.x, pose.y, self.cfg.robot.radius, *cell, self.layout.cell_size
        ) < RELEASE_CLEARANCE

    def _aisles(self, occupied: Sequence[Cell], pose: Pose) -> dict[str, int]:
        """Aisles our body is in, with the direction we appear to be driving."""
        out = {}
        for cell in occupied:
            zone = self.layout.zone_at(cell)
            if zone is not None and zone.kind is ZoneKind.AISLE:
                facing = NORTHBOUND if math.sin(pose.theta) >= 0 else SOUTHBOUND
                out[zone.id] = facing if self.cfg.coordination.directional_aisles else EXCLUSIVE
        return out

    def _needs(self, now: float, pose: Pose, v: float) -> list[tuple[int, Want]]:
        """(path index, resource) for the next cells, in the order they must be obtained.

        An aisle or bay is obtained before entering the crossing in front of it. Otherwise a robot
        waiting for the aisle would stand exactly where the robot inside has to come out.
        """
        path, i = self.tracker.path, self.tracker.index
        inside = self.layout.zone_at(self.layout.cell_at(pose.x, pose.y))
        out: list[tuple[int, Want]] = []
        seen: set[str] = set()

        def need(index: int, resource: str, mode: int = EXCLUSIVE, within: bool = False) -> None:
            if resource not in seen:
                seen.add(resource)
                out.append((index, Want(resource, mode, within)))

        committed = self._committed(pose, v)
        for j in range(i + 1, min(len(path), i + 1 + self.cfg.coordination.lookahead)):
            if self._held_back(j, i, now) and j > committed:
                break
            zone = self.layout.zone_at(path[j])
            k = j
            if zone is not None and zone.kind is ZoneKind.INTERSECTION:
                while k + 1 < len(path) and self.layout.zone_at(path[k + 1]) == zone:
                    k += 1
            if k + 1 < len(path):
                ahead = self.layout.zone_at(path[k + 1])
                if ahead is not None and ahead != zone and ahead.kind is ZoneKind.AISLE:
                    need(j, ahead.id, self._mode(path[k], path[k + 1]))
            # Obtain a bay before pulling up to it, so that whoever is inside can get out.
            apron = BAY_APRON if self.cfg.coordination.clear_bay_exits else 1
            for near in path[j + 1: j + 1 + apron]:
                ahead = self.layout.zone_at(near)
                if ahead is not None and ahead.kind is ZoneKind.BAY:
                    need(j, cell_key(near))
            if zone is not None and zone.kind is ZoneKind.AISLE:
                need(j, zone.id, self._mode(path[j - 1], path[j]), zone == inside)
            need(j, cell_key(path[j]))
        return out

    def _committed(self, pose: Pose, v: float) -> int:
        """Last path index that we can no longer avoid entering, because of our braking distance.

        Whatever our plan now says, these cells must stay claimed until we are through.
        """
        path, i = self.tracker.path, self.tracker.index
        if i + 1 >= len(path):
            return i
        (ax, ay), (bx, by) = self.layout.centre(path[i]), self.layout.centre(path[i + 1])
        size = self.layout.cell_size
        moved = ((pose.x - ax) * (bx - ax) + (pose.y - ay) * (by - ay)) / size
        reach = moved + v * v / (2 * BRAKE_USE * self.cfg.robot.max_brake) - 0.05
        # Cell j is avoidable if we can stop at the centre of cell j - 1.
        return min(self.limit, i + math.ceil(reach / size)) if reach > 0 else i

    def _mode(self, a: Cell, b: Cell) -> int:
        if not self.cfg.coordination.directional_aisles:
            return EXCLUSIVE
        return NORTHBOUND if b.y > a.y else SOUTHBOUND

    def _held_back(self, j: int, i: int, now: float) -> bool:
        """Whether the plan says to let somebody else use cell j first."""
        if not self.cfg.coordination.time_aware or j >= len(self.enter):
            return False
        cell_time = self.cfg.planning.cell_time
        waits = self.enter[j] - self.enter[j - 1] - cell_time - self.cfg.planning.uturn_time > 0.5
        return waits and now < self.enter[j] - (j - i - 1) * cell_time - 0.5

    def _note_yielding(self, now: float, going: bool) -> None:
        """Remember whom the plan makes us wait for.

        Peers must know this. Two robots that each plan to let the other go first would otherwise
        wait for ever, and no wait-for graph could show it.
        """
        path, i = self.tracker.path, self.tracker.index
        if going or i + 1 >= len(path) or not self._held_back(i + 1, i, now):
            self._yielding, self._yielding_since = (), None
            return
        slots = self._reserved.conflicts(path[i + 1], now, self.enter[i + 1])
        self._yielding = tuple(sorted({s.owner for s in slots}))
        if self._yielding_since is None:
            self._yielding_since = now

    # -- negotiation ---------------------------------------------------------------------------

    def _score(self, resource: str, waited: float) -> int:
        """Rank of our claim: what giving way would cost us, in tenths of a second."""
        cfg = self.cfg.coordination
        if cfg.central:
            return self._planned_order(resource)
        if not cfg.negotiate:
            return 0  # ties are decided by robot ID
        cost = self.urgency * cfg.urgency_weight + cfg.aging * waited
        if resource in self.layout.zones:
            cost += self._detour(resource)
        if self.cfg.learning.enabled:
            cost = max(0.0, cost + rank_bonus(self.cfg.learning, self.situation))
        return round(10 * cost)

    def _planned_order(self, resource: str) -> int:
        """Baseline B1: whoever the coordinator scheduled first goes first."""
        path, i = self.tracker.path, self.tracker.index
        zone = self.layout.zones.get(resource)
        for j in range(i, min(len(path), len(self.enter))):
            if (path[j] in zone.cells) if zone is not None else (cell_key(path[j]) == resource):
                return max(0, round(10 * (100_000 - self.enter[j])))
        return 0

    def _detour(self, aisle: str) -> float:
        """Extra seconds if we had to avoid this aisle altogether."""
        key = (self._path_id, aisle)
        if key not in self._yield_cost:
            limit = self.cfg.coordination.max_yield_cost
            path, i = self.tracker.path, self.tracker.index
            extra = limit
            cells = set(self.layout.zones[aisle].cells)
            if self.goal is not None and self.goal not in cells and path[i] not in cells:
                closed = CostModel(
                    self.layout, self.cfg.planning, self.rules, self.closed_cells() | cells
                )
                usual = CostModel(self.layout, self.cfg.planning, self.rules, self.closed_cells())
                other, direct = (astar(m, path[i], self.goal) for m in (closed, usual))
                if other is not None and direct is not None:
                    extra = min(limit, max(0.0, other[1] - direct[1]))
            self._yield_cost[key] = extra
        return self._yield_cost[key]

    def _explain_priority(self, now: float, peers: Sequence[PeerView]) -> None:
        """Log who won when two robots wanted the same resource at the same time."""
        by_id = {p.id: p for p in peers}
        resource = self.book.blocked_resource
        if resource is None:
            self._announced = None
            return
        for blocker in self.book.blockers:
            theirs = by_id[blocker].claims.get(resource) if blocker in by_id else None
            if theirs is None or theirs[2] or self._announced == (resource, blocker):
                continue
            mine = self.book.claims[resource].score
            if not outranks((theirs[1], blocker), (mine, self.robot_id)):
                continue
            self._announced = (resource, blocker)
            self.log.add(
                now, "priority_lost", peer=blocker, resource=self.describe(resource),
                mine=mine, theirs=theirs[1],
            )

    def describe(self, resource: str) -> str:
        if "," not in resource:
            return f"aisle {resource}"
        x, y = resource.split(",")
        zone = self.layout.zone_at(Cell(int(x), int(y)))
        return f"cell ({x}, {y}) in {zone.id if zone else '?'}"

    # -- route choice --------------------------------------------------------------------------

    def closed_cells(self) -> set[Cell]:
        """Every cell believed to be blocked, from our lidar, from peers and from silent robots."""
        ghosts = {g.cell for g in self.ghosts.values() if not g.gone}
        here = self.tracker.path[self.tracker.index]
        closed = self._blocked | set(self.hazards) | ghosts | self.rules_of_site.closed_for(here)
        closed.discard(here)
        return closed

    def _choose_route(self, now: float, pose: Pose, v: float, peers: Sequence[PeerView]) -> None:
        if self.goal is None:
            return
        path, i = self.tracker.path, self.tracker.index
        if self.refuge_until is not None:
            if not self.tracker.done:
                pass  # still driving to the refuge
            elif now < self.refuge_until:
                return
            else:
                self.refuge_until = None
        heading_to_goal = path[-1] == self.goal
        closed = self.closed_cells()
        obstacle = next((c for c in path[i + 1:] if c in closed), None)
        if self.refuge_until is not None and obstacle is None:
            return
        if self.cfg.coordination.central:
            self._follow_order(now, pose, closed)
            return
        if not heading_to_goal or obstacle is not None:
            if now < self._next_look and obstacle is None:
                return
            if obstacle is not None and self.unreachable and now < self._next_look:
                return
            self.refuge_until = None
            self._replan(now, pose, v, peers, obstacle)
            self._next_look = now + self.cfg.coordination.reconsider_every
        elif self.cfg.coordination.time_aware and now >= self._next_look and not self.tracker.done:
            self._next_look = now + self.cfg.coordination.reconsider_every
            self._reconsider(now, pose, v, peers)

    def _follow_order(self, now: float, pose: Pose, closed: set[Cell]) -> None:
        """Baseline B1: adopt the coordinator's route if it fits where we are now."""
        order, self.order = self.order, None
        if order is None or not order[0] or order[0][-1] != self.goal:
            return
        cells, enter = order
        path = self.tracker.path
        anchor, _, _ = self._anchor(now, closed)
        if cells[0] not in path[anchor:]:
            if path[anchor] not in cells:
                return  # outdated; the next one will fit
            k = cells.index(path[anchor])  # we have moved on along the ordered route
            cells, enter = cells[k:], enter[k:]
        else:
            anchor += path[anchor:].index(cells[0])
        self.refuge_until = None
        if path[anchor:] == cells:
            self.enter[anchor:] = enter
        else:
            self._adopt(pose, anchor, cells, enter)
            self.reroutes += path[-1] == self.goal

    def anchor_message(self, now: float) -> tuple[int, int, int | None, float]:
        """For a coordinator: where our route may still be changed, and when we get there."""
        end, arrival, facing = self._anchor(now, self.closed_cells())
        cell = self.tracker.path[end]
        return cell.x, cell.y, facing, round(arrival - now, 2)

    def _anchor(self, now: float, closed: set[Cell]) -> tuple[int, float, int | None]:
        """Path index from which the route may still change, when we get there, and our heading.

        Cells already granted to us are kept, since we may be unable to stop before them.
        """
        path, i = self.tracker.path, self.tracker.index
        end = min(self.limit, len(path) - 1)
        for j in range(i + 1, end + 1):
            if path[j] in closed:
                end = j - 1
                break
        end = max(i, end)
        facing = direction(path[end - 1], path[end]) if end > 0 else None
        return end, now + (end - i) * self.cfg.planning.cell_time, facing

    def _model(self, now: float, start: Cell, closed: set[Cell]) -> CostModel:
        crowding = self.crowding(now) if self.cfg.coordination.congestion else {}
        return CostModel(self.layout, self.cfg.planning, self.rules, closed - {start}, crowding)

    def crowding(self, now: float) -> dict[str, float]:
        """Predicted crowding per zone: how many peers announced to use it within the horizon."""
        cfg, users = self.cfg.coordination, dict[str, int]()
        for intent in self.intents.values():
            zones = set()
            for cell, _, until in intent.slots:
                zone = self.layout.zone_at(cell)
                if zone is not None and until > now:
                    zones.add(zone.id)
            for zone_id in zones:
                users[zone_id] = users.get(zone_id, 0) + 1
        alpha = cfg.crowding_alpha
        if self.cfg.learning.enabled:
            alpha *= crowding_factor(self.cfg.learning, self.situation)
        factors = {}
        for zone_id, count in users.items():
            capacity = max(1.0, len(self.layout.zones[zone_id].cells) / 4)
            factors[zone_id] = 1 + alpha * (count / capacity) ** cfg.crowding_beta
        return factors

    def _table(self, now: float, start: Cell, peers: Sequence[PeerView]) -> ReservationTable:
        """Reservations we must respect: all of a stronger peer's path, but only the unavoidable
        part of a weaker peer's path, because that peer will plan around us."""
        table = self._reserved = ReservationTable()
        for peer in peers:
            if peer.link is Link.LOST:
                continue
            if peer.parked:
                for cell in peer.held_cells:
                    if cell != start:
                        table.add(cell, -FOREVER, FOREVER, peer.id)
                continue
            intent = self.intents.get(peer.id)
            stronger = intent is not None and outranks(
                (intent.priority, peer.id), (self.urgency, self.robot_id)
            )
            for cell in peer.held_cells:
                if cell != start:
                    table.add(cell, now - 1, now + 2.5, peer.id)
            if intent is None or self.robot_id in peer.waiting_on:
                continue  # a robot waiting for us cannot go first, whatever it announced
            aisles = {z for z, (_, _, held) in peer.claims.items() if held and "," not in z}
            for cell, begin, end in intent.slots:
                zone = self.layout.zone_at(cell)
                committed = zone is not None and zone.id in aisles
                if cell != start and (stronger or committed):
                    table.add(cell, begin - PAD_BEFORE, end + PAD_AFTER, peer.id)
        return table

    def _guide(self, start: Cell, closed: set[Cell]) -> DStarLite:
        assert self.goal is not None
        if self.distances is None:
            self.distances = DStarLite(self.layout, start, self.goal, closed)
        else:
            self.distances.move_start(start)
            self.distances.set_blocked(closed)
        return self.distances

    def _find(
        self, now: float, start: Cell, t0: float, facing: int | None, closed: set[Cell],
        peers: Sequence[PeerView],
    ) -> tuple[list[Cell], list[float]] | None:
        """Best route from ``start`` with planned entry times, or None if there is none at all."""
        assert self.goal is not None
        guide = self._guide(start, closed)
        if guide.distance(start) == INF:
            return None
        cell_time = self.cfg.planning.cell_time
        model = self._model(now, start, closed)
        if self.cfg.coordination.time_aware:
            plan = sipp(
                model, self._table(now, start, peers), start, self.goal, t0, facing,
                heuristic=lambda c: guide.distance(c) * cell_time, stay=self.stay,
            )
            if plan is not None:
                return list(plan.cells), list(plan.enter)
        found = astar(model, start, self.goal, facing,
                      heuristic=lambda c: guide.distance(c) * cell_time)
        if found is None:
            return None
        return found[0], [0.0] * len(found[0])

    def _replan(
        self, now: float, pose: Pose, v: float, peers: Sequence[PeerView], obstacle: Cell | None
    ) -> None:
        assert self.goal is not None
        closed = self.closed_cells()
        anchor, t0, facing = self._anchor(now, closed)
        start = self.tracker.path[anchor]
        found = self._find(now, start, t0, facing, closed, peers)
        if found is None:
            if not self.unreachable:
                self.log.add(now, "no_route", goal=tuple(self.goal))
            self.unreachable = True
            self._adopt(pose, anchor, [start], [now])
            return
        self.unreachable = False
        self._adopt(pose, anchor, *found)
        if obstacle is not None:
            zone = self.layout.zone_at(obstacle)
            self._count_reroute(now)
            name = zone.id if zone else "?"
            self.log.add(now, "reroute_blocked", cell=tuple(obstacle), zone=name)

    def _count_reroute(self, now: float) -> None:
        self.reroutes += 1
        self.rerouted_at = now

    def _reconsider(self, now: float, pose: Pose, v: float, peers: Sequence[PeerView]) -> None:
        """Compare our route with the best one, given what the peers now announce."""
        closed = self.closed_cells()
        anchor, t0, facing = self._anchor(now, closed)
        rest = self.tracker.path[anchor:]
        if len(rest) < 2 or not peers:
            return
        model, table = self._model(now, rest[0], closed), self._table(now, rest[0], peers)
        current: Plan | None = schedule(model, table, rest, t0, facing)
        ideal = schedule(model, ReservationTable(), rest, t0, facing)
        gain_needed = self.cfg.coordination.switch_gain
        if self.cfg.learning.enabled:
            gain_needed *= switch_factor(self.cfg.learning, self.situation)
        if current is not None and ideal is not None and current.cost <= ideal.cost + gain_needed:
            self.enter[anchor:] = current.enter
            return
        found = self._find(now, rest[0], t0, facing, closed, peers)
        if found is None:
            return
        best = schedule(model, table, found[0], t0, facing)
        if found[0] == rest or (
            current is not None and best is not None
            and best.cost > current.cost - gain_needed
        ):
            if current is not None:
                self.enter[anchor:] = current.enter
            elif found[0] == rest:
                self.enter[anchor:] = found[1]
            return
        others = sorted({
            slot.owner for cell, begin, end in (ideal.occupancy() if ideal else [])
            for slot in table.conflicts(cell, begin, end)
        })
        self._adopt(pose, anchor, *found)
        self._count_reroute(now)
        why: dict[str, Any] = {
            "goal": tuple(self.goal or ()), "peers": ", ".join(others) or "crowded zones"}
        if current is None:
            self.log.add(now, "reroute_conflict", **why)
        elif best is None:
            self.log.add(now, "reroute_around", **why)
        else:
            self.log.add(now, "reroute_traffic", gain=current.cost - best.cost, **why)

    def _adopt(
        self, pose: Pose, anchor: int, cells: Sequence[Cell], enter: Sequence[float]
    ) -> None:
        """Join a new route onto the part of the path that is kept."""
        path, i = self.tracker.path, self.tracker.index
        kept, kept_enter = path[i:anchor], self.enter[i:anchor]
        new, times = [*kept, *cells], [*kept_enter, *enter]
        cx, cy = self.layout.centre(path[i])
        moved_on = math.hypot(pose.x - cx, pose.y - cy) > 0.12 and i + 1 < len(path)
        if moved_on and (len(new) < 2 or new[1] != path[i + 1]):
            # We are between two cells and the new route leaves from the first one, so drive back
            # to its centre before turning; cutting the corner could touch a rack.
            new, times = [path[i + 1], *new], [0.0, *times]
            kept = []
        self.tracker.set_path(new)
        self.enter = times
        self.limit = len(kept)  # what was granted on the part we keep is still granted
        self._path_id += 1

    # -- recovery ------------------------------------------------------------------------------

    def _recover(self, now: float, pose: Pose, peers: Sequence[PeerView]) -> None:
        """Resolve circular waiting, and as a last resort any long standstill."""
        cfg = self.cfg.coordination
        since, index, path_id = self._progress
        if (index, path_id) != (self.tracker.index, self._path_id) or not self.waiting:
            self._progress = (now, self.tracker.index, self._path_id)
            since = now
            if self._deadlock_since is not None and not self.waiting:
                self.deadlock_time += now - self._deadlock_since
                self._deadlock_since = None
        if not self.waiting or now < self.cannot_yield_until:
            return
        waited = now - since
        if cfg.deadlock_detection:
            waits = {p.id: p.waiting_on for p in peers if p.link is not Link.LOST}
            waits[self.robot_id] = self.waiting_on(now)
            cycle = self.monitor.update(waits, now)
            if cycle is not None:
                scores = {p.id: p.wait_score for p in peers}
                scores[self.robot_id] = self.wait_score
                unable = [p.id for p in peers if p.cannot_yield]
                victim = choose_victim(cycle, scores, unable)
                if victim == self.robot_id:
                    self.deadlocks += 1
                    self._deadlock_since = now
                    self.log.add(now, "deadlock", members=" and ".join(sorted(cycle)),
                                 victim=victim)
                    self.monitor.reset(now)
                    self._step_aside(now, pose, peers, [r for r in cycle if r != self.robot_id])
                    return
        else:
            weaker = all(outranks((0, b), (0, self.robot_id)) for b in self.book.blockers)
            if waited > cfg.block_timeout * (1 if weaker else 2):
                self._around_or_aside(now, pose, peers, waited)
                return
        if waited > cfg.stall_timeout:
            self._around_or_aside(now, pose, peers, waited)

    def _around_or_aside(
        self, now: float, pose: Pose, peers: Sequence[PeerView], waited: float
    ) -> None:
        """Take a route that avoids the robots in our way, or make room for them."""
        names = list(self.book.blockers)
        in_way = {c for p in peers if p.id in names for c in p.held_cells}
        closed = self.closed_cells() | in_way
        anchor, _, facing = self._anchor(now, closed)
        start = self.tracker.path[anchor]
        self._progress = (now, self.tracker.index, self._path_id)
        if self.goal is not None and self.goal not in in_way:
            found = astar(self._model(now, start, closed), start, self.goal, facing)
            if found is not None and found[0] != self.tracker.path[anchor:]:
                self._adopt(pose, anchor, found[0], [0.0] * len(found[0]))
                self._count_reroute(now)
                self.log.add(now, "reroute_timeout", waited=waited, peers=", ".join(names))
                return
        self._step_aside(now, pose, peers, names)

    def _step_aside(
        self, now: float, pose: Pose, peers: Sequence[PeerView], others: Sequence[str]
    ) -> None:
        """Drive to the nearest spot where we are in nobody's way and wait there briefly."""
        closed = self.closed_cells()
        for peer in peers:
            closed.update(peer.held_cells)
        anchor, _, facing = self._anchor(now, closed)
        start = self.tracker.path[anchor]
        route = self._nearest_refuge(start, facing, closed)
        if route is None:
            self.cannot_yield_until = now + 5.0
            return
        self._adopt(pose, anchor, route, [0.0] * len(route))
        self.refuge_until = now + (
            len(route) * self.cfg.planning.cell_time + self.cfg.coordination.refuge_time
        )
        self.retreats += 1
        self.log.add(now, "retreat", cell=tuple(route[-1]), peers=" and ".join(others))

    def _nearest_refuge(
        self, start: Cell, facing: int | None, closed: set[Cell]
    ) -> list[Cell] | None:
        """Uniform-cost search for a wide-lane cell that is on no peer's announced path."""
        busy = {c for i in self.intents.values() for c, _, _ in i.slots}
        model = CostModel(self.layout, self.cfg.planning, self.rules, closed - {start})
        queue: list[tuple[float, int, Cell, int | None, tuple[Cell, ...]]] = [
            (0.0, 0, start, facing, (start,))
        ]
        done: set[Cell] = set()
        count = 0
        while queue:
            cost, _, cell, heading, route = heapq.heappop(queue)
            if cell in done:
                continue
            done.add(cell)
            zone = self.layout.zone_at(cell)
            wide = zone is not None and zone.kind in (ZoneKind.CROSS_AISLE, ZoneKind.SIDE_LANE)
            if cell != start and wide and cell not in busy:
                return list(route)
            for nxt in self.layout.neighbours(cell):
                if nxt in done or not model.passable(nxt):
                    continue
                new = direction(cell, nxt)
                count += 1
                step = model.turn_time(heading, new) + model.move_time() + model.penalty(nxt, new)
                heapq.heappush(queue, (cost + step, count, nxt, new, (*route, nxt)))
        return None

    # -- silent robots -------------------------------------------------------------------------

    def peer_lost(self, peer: PeerView, now: float) -> None:
        self.ghosts[peer.id] = Ghost(self.layout.cell_at(*peer.pose[:2]), now - peer.age)
        self.intents.pop(peer.id, None)

    def peer_found(self, peer_id: str) -> None:
        self.ghosts.pop(peer_id, None)

    def observe(self, sees_empty: Callable[[Cell], bool]) -> list[Cell]:
        """Check remembered blockages against the newest scan. Returns those now seen empty."""
        cleared = [c for c in self.hazards if c not in self._blocked and sees_empty(c)]
        for cell in cleared:
            del self.hazards[cell]
        known = self._blocked | set(self.hazards)
        for ghost in self.ghosts.values():
            ghost.located = any(
                abs(c.x - ghost.cell.x) + abs(c.y - ghost.cell.y) <= 1 for c in known
            )
            if not ghost.located and sees_empty(ghost.cell):
                ghost.gone = True
        return cleared

    def expire_hazards(self, now: float) -> None:
        oldest = now - self.cfg.coordination.hazard_memory
        self.hazards = {c: t for c, t in self.hazards.items() if t >= oldest}

    def _speed_cap(self, now: float, pose: Pose, peers: Sequence[PeerView]) -> float:
        cfg = self.cfg.coordination
        if self.ghosts and all(p.link is Link.LOST for p in peers):
            return cfg.isolated_speed
        for ghost in self.ghosts.values():
            if ghost.located:
                continue
            reach = 3.0 + cfg.isolated_speed * (now - ghost.last_heard)
            if math.dist(pose[:2], self.layout.centre(ghost.cell)) < reach:
                return cfg.wary_speed
        return self.cfg.robot.max_speed

    # -- messages ------------------------------------------------------------------------------

    @property
    def wait_score(self) -> int:
        claim = self.book.claims.get(self.book.blocked_resource or "")
        return claim.score if claim is not None else 0

    def waiting_on(self, now: float) -> tuple[str, ...]:
        """Peers we have been waiting for, ignoring the short delays of normal negotiation."""
        if self._yielding_since is not None:
            return self._yielding
        since = self.book.blocked_since
        return self.book.refusers if since is not None and now - since > 0.5 else ()

    def forecast(self, now: float) -> list[tuple[Cell, float, float]]:
        """When we expect to be in each cell of our path."""
        path, i = self.tracker.path, self.tracker.index
        if not path:
            return []
        plan, horizon = self.cfg.planning, now + self.cfg.coordination.intent_horizon
        model = CostModel(self.layout, plan, self.rules)
        out: list[tuple[Cell, float, float]] = []
        t, begin = now, now
        facing = direction(path[i - 1], path[i]) if i > 0 else None
        for j in range(i + 1, len(path)):
            new = direction(path[j - 1], path[j])
            start = t + model.turn_time(facing, new)
            if self._held_back(j, i, now):
                start = max(start, self.enter[j])
            if j == self.limit + 1 and self.waiting:
                start = max(start, now + 1.0)
            done = start + plan.cell_time
            out.append((path[j - 1], begin, done))
            t, begin, facing = done, start, new
            if start > horizon:
                return out
        out.append((path[-1], begin, t + self.stay))
        return out
