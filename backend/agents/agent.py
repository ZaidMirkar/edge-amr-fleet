"""One robot's onboard program. Its whole world is SensorFrames and packets from other robots."""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from backend.agents.decision_log import DecisionLog
from backend.agents.localization import Localizer
from backend.agents.mission import Mission, Phase
from backend.agents.navigator import Navigator, PeerIntent
from backend.agents.perception import Perception
from backend.agents.site_rules import SiteRules
from backend.agents.tracking import PathTracker
from backend.collision_avoidance.prediction import Prediction, predict
from backend.collision_avoidance.right_of_way import PeerView, outranks
from backend.collision_avoidance.shield import SafetyShield
from backend.communication.codec import MsgType, Packet, PacketError
from backend.communication.peers import Link
from backend.communication.radio import Radio
from backend.core.config import Config
from backend.core.types import ActuatorCommand, Cell, OperatingState, Pose, SensorFrame
from backend.core.types import VelocityCommand as Velocity
from backend.core.untrusted import number, whole
from backend.environment.layout import WarehouseLayout

log = logging.getLogger(__name__)
BAD_BODY = (AttributeError, KeyError, IndexError, TypeError, ValueError, OverflowError)
PREDICT_RANGE = 12.0   # metres; robots further apart cannot meet within the horizon
RISK_ALERT = 0.3


@dataclass
class AgentOutput:
    """What one step produces: a command for the body and packets for the network."""

    command: ActuatorCommand
    packets: list[bytes] = field(default_factory=list)


class RobotAgent:
    """``step`` is the only entry point. There are no hidden inputs such as clocks or sockets."""

    def __init__(
        self, robot_id: str, cfg: Config, start: Pose, boot: int = 0, key: bytes | None = None
    ) -> None:
        self.id = robot_id
        self.cfg = cfg
        self.layout = WarehouseLayout(cfg.warehouse)
        self.localizer = Localizer(start, cfg.sensors)
        self.perception = Perception(
            self.layout, cfg.agent.obstacle_confirm, cfg.simulation.scan_hz
        )
        self.tracker = PathTracker(self.layout, cfg.robot, cfg.agent.cruise_speed)
        self.shield = SafetyShield(cfg.robot, cfg.agent)
        self.radio = Radio(robot_id, cfg.communication, boot, key)
        self.peers = self.radio.peers
        self.log = DecisionLog(robot_id)
        self.nav = Navigator(robot_id, boot, cfg, self.layout, self.tracker, self.log)
        home = self.layout.cell_at(start.x, start.y)
        self.mission = Mission(robot_id, cfg, self.layout, self.nav, self.log, home)
        self.rules = SiteRules()
        self.state = OperatingState.IDLE
        self.views: dict[str, PeerView] = {}
        self.predictions: list[Prediction] = []
        self.visits: deque[Cell] = deque()
        self.visited = 0
        self.scripted = False  # destinations come from visit(), not from tasks
        self._shielded = False
        self._was_isolated = False
        self._acknowledged: dict[str, int] = {}
        self._cleared: dict[Cell, float] = {}
        self._next_prediction = 0.0

    @property
    def pose(self) -> Pose:
        """Estimated pose."""
        return self.localizer.pose

    def visit(self, cells: Iterable[Cell]) -> None:
        """Drive to these cells in order instead of taking tasks. For traffic tests."""
        self.scripted = True
        self.visits.extend(cells)

    @property
    def isolated(self) -> bool:
        """True when robots are known to exist but contact with all of them is lost."""
        return bool(self.views) and not self.peers.with_link(Link.ALIVE, Link.SUSPECT)

    # -- main step -----------------------------------------------------------------------------

    def step(self, frame: SensorFrame, inbox: Sequence[bytes] = ()) -> AgentOutput:
        now = frame.time
        self.localizer.predict(frame.odometry)
        if frame.pose_fix is not None:
            self.localizer.correct(frame.pose_fix)
        for packet in self.radio.receive(list(inbox), now):
            self._handle(packet, now)
        self._update_links(now)
        if frame.scan is not None:
            self._look(frame, now)

        views = [v for _, v in sorted(self.views.items())]
        action, item = self._decide(frame, views)
        limit, cap = self.nav.step(
            now, self.pose, frame.odometry.v, views, self.perception.blocked
        )
        wanted = self.tracker.step(self.pose, frame.odometry.v, limit, cap)
        velocity = self._apply_shield(frame, wanted)
        if self.rules.stop:
            velocity, action, item = Velocity(), None, None
        self._predict(frame, now)
        self._update_state(frame)
        self._publish(frame)
        return AgentOutput(ActuatorCommand(velocity, action, item), self.radio.drain())

    def _decide(
        self, frame: SensorFrame, views: Sequence[PeerView]
    ) -> tuple[str | None, str | None]:
        """Choose a destination and an action for the robot body."""
        if self.rules.stop:
            return None, None  # freeze the mission; it continues where it was
        if not self.scripted:
            return self.mission.step(frame, views, abs(frame.odometry.v) < 0.03)
        if self.nav.goal is not None and self.nav.arrived:
            self.nav.set_goal(None)
            self.visited += 1
        if self.nav.unreachable and self.visits:
            self.nav.set_goal(None)  # try the next one instead of waiting for ever
        if self.nav.goal is None and self.visits:
            self.nav.set_goal(self.visits.popleft())
        return None, None

    @property
    def parked(self) -> bool:
        """Standing with no intention to move, so others should plan around us."""
        if not self.tracker.done:
            return False
        return self.nav.goal is None or self.mission.phase is Phase.CHARGING

    # -- senses --------------------------------------------------------------------------------

    def _look(self, frame: SensorFrame, now: float) -> None:
        assert frame.scan is not None
        scan = frame.scan
        self.localizer.match_scan(scan, self.layout)
        before = set(self.perception.blocked)
        known = [(x, y) for x, y, _ in self._peer_poses(now)]
        self.perception.update(self.pose, scan, known)
        for cell in before - self.perception.blocked:
            self._cleared[cell] = now
            self.nav.hazards.pop(cell, None)
        for cell in self.perception.blocked:
            self._cleared.pop(cell, None)
        for cell in self.nav.observe(lambda c: self.perception.sees_through(self.pose, scan, c)):
            self._cleared[cell] = now
        self.nav.expire_hazards(now)

    def _apply_shield(self, frame: SensorFrame, wanted: Velocity) -> Velocity:
        receding = [(x, y) for x, y, closing in self._peer_poses(frame.time) if closing <= 0.05]
        # With a silent robot around, also react to objects that are only close to our lane.
        extra = 0.2 if self.nav.ghosts else 0.0
        limit = self.shield.limit(
            self.pose, self.perception.points, self.perception.foreign, receding, extra
        )
        stopped = wanted.v > 0.05 and limit < 0.02
        if stopped and not self._shielded:
            self.log.add(frame.time, "shield_stop", gap=2 * self.cfg.agent.foreign_margin)
        self._shielded = stopped
        return Velocity(min(wanted.v, limit), wanted.w)

    # -- messages in ---------------------------------------------------------------------------

    def _handle(self, packet: Packet, now: float) -> None:
        """Use one packet. A peer with faulty software must not be able to crash us."""
        try:
            if packet.type is MsgType.STATE:
                peer = self.peers.peers[packet.sender]
                self.views[packet.sender] = PeerView.parse(
                    packet.sender, peer.link, 0.0, packet.boot, packet.body
                )
            elif packet.type is MsgType.INTENT:
                slots = [
                    (Cell(whole(x), whole(y)), now + number(a) / 10, now + number(b) / 10)
                    for x, y, a, b in packet.body["r"]
                ]
                self.nav.intents[packet.sender] = PeerIntent(number(packet.body["u"]), slots, now)
            elif packet.type is MsgType.TASKS:
                self.mission.receive(packet.sender, packet.body, now)
            elif packet.type is MsgType.PLAN:
                body = packet.body
                if body["to"] == self.id and self.cfg.coordination.central:
                    cells = [Cell(x, y) for x, y in body["r"]]
                    self.nav.order = cells, [now + t for t in body["t"]]
                    self.mission.ordered = body["j"]
            elif packet.type is MsgType.RULES:
                self._obey(SiteRules.parse(packet.body), now)
            elif packet.type is MsgType.HAZARD:
                for x, y in packet.body["b"]:
                    cell = Cell(x, y)
                    if self.layout.is_free(cell) and cell not in self._cleared:
                        self.nav.hazards[cell] = now
                for x, y in packet.body["c"]:
                    self.nav.hazards.pop(Cell(x, y), None)
        except BAD_BODY as exc:
            self.peers.stats.malformed += 1
            log.warning("%s: bad %s from %s: %r", self.id, packet.type.name, packet.sender, exc)

    def _obey(self, rules: SiteRules, now: float) -> None:
        """Adopt the operator's rules if they are newer than ours, whoever told us."""
        old = self.rules
        if rules.version <= old.version:
            return
        self.rules = self.nav.rules_of_site = rules
        if rules.stop != old.stop:
            self.log.add(now, "stopped" if rules.stop else "released")
        if rules.zones != old.zones:
            names = ", ".join(name for name, _ in rules.zones) or "none"
            self.log.add(now, "zones", names=names)

    def _update_links(self, now: float) -> None:
        for peer_id, old, new in self.peers.refresh(now):
            if new is Link.LOST:
                silence = self.cfg.communication.lost_after
                self.log.add(now, "peer_lost", peer=peer_id, silence=silence)
                if peer_id in self.views:
                    self.nav.peer_lost(self.views[peer_id], now)
            elif old is Link.LOST:
                self.log.add(now, "peer_found", peer=peer_id)
                self.nav.peer_found(peer_id)
        for peer_id, view in self.views.items():
            view.link = self.peers.peers[peer_id].link
            view.age = self.peers.age(peer_id, MsgType.STATE, now)
        if self.isolated != self._was_isolated:
            self._was_isolated = self.isolated
            if self.isolated:
                speed = self.cfg.coordination.isolated_speed
                self.log.add(now, "isolated", speed=speed)
            else:
                self.log.add(now, "reconnected")

    def _peer_poses(self, now: float) -> list[tuple[float, float, float]]:
        """Present (x, y, speed towards us) of reachable peers, extrapolated from their messages."""
        out = []
        for view in self.views.values():
            if view.link is Link.LOST:
                continue
            travel = view.v * min(0.5, view.age)
            c, s = math.cos(view.pose.theta), math.sin(view.pose.theta)
            px, py = view.pose.x + travel * c, view.pose.y + travel * s
            dx, dy = self.pose.x - px, self.pose.y - py
            dist = math.hypot(dx, dy) or 1.0
            out.append((px, py, view.v * (c * dx + s * dy) / dist))
        return out

    # -- prediction ----------------------------------------------------------------------------

    def _waypoints(
        self, slots: Sequence[tuple[Cell, float, float]], pose: Pose, now: float
    ) -> list[tuple[float, float, float]]:
        """Turn announced cell times into (seconds from now, x, y)."""
        cell_time = self.cfg.planning.cell_time
        points = [(0.0, pose.x, pose.y)]
        for i, (cell, begin, end) in enumerate(slots[1:], start=1):
            x, y = self.layout.centre(cell)
            leave = slots[i + 1][1] if i + 1 < len(slots) else end
            for t in (begin + cell_time - now, leave - now):
                if t > points[-1][0]:
                    points.append((t, x, y))
        return points

    def _predict(self, frame: SensorFrame, now: float) -> None:
        """Look for future conflicts five times a second, and rethink the route if there is one."""
        if now < self._next_prediction:
            return
        self._next_prediction = now + 0.2
        self.predictions = []
        near = [
            v for v in self.views.values()
            if v.link is not Link.LOST and v.id in self.nav.intents
            and math.dist(v.pose[:2], self.pose[:2]) < PREDICT_RANGE
        ]
        if not near:
            return
        mine = self._waypoints(self.nav.forecast(now), self.pose, now)
        velocity = _velocity(self.pose, frame.odometry.v)
        for view in near:
            intent = self.nav.intents[view.id]
            theirs = self._waypoints(intent.slots, view.pose, now)
            found = predict(
                view.id, mine, theirs, velocity, _velocity(view.pose, view.v),
                self.cfg.robot.radius, 0.05 + self.localizer.xy_std, 0.05,
            )
            if found.risk < RISK_ALERT:
                continue
            self.predictions.append(found)
            stronger = outranks((intent.priority, view.id), (self.nav.urgency, self.id))
            if stronger:
                self.nav.look_again(now)

    @property
    def risk(self) -> float:
        return max((p.risk for p in self.predictions), default=0.0)

    # -- messages out --------------------------------------------------------------------------

    def _update_state(self, frame: SensorFrame) -> None:
        now = frame.time
        phase = self.mission.phase
        if self.rules.stop:
            self.state = OperatingState.EMERGENCY_STOP
        elif self.isolated:
            self.state = OperatingState.COMMUNICATION_DEGRADED
        elif phase is Phase.CHARGING:
            self.state = OperatingState.CHARGING
        elif self.parked:
            self.state = OperatingState.IDLE
        elif phase is Phase.PICKING:
            self.state = OperatingState.PICKING
        elif now - self.nav.rerouted_at < 1.5:
            self.state = OperatingState.REROUTING
        elif abs(frame.odometry.v) < 0.05 and (self.nav.waiting or self._shielded):
            self.state = OperatingState.WAITING
        elif phase in (Phase.TO_DROP, Phase.DROPPING):
            self.state = OperatingState.DELIVERING
        else:
            self.state = OperatingState.MOVING

    def _for_coordinator(self, now: float) -> dict[str, Any]:
        """Extra fields that only the centralized baseline needs."""
        goal = self.nav.goal
        return {"g": None if goal is None else tuple(goal), "u": self.nav.urgency,
                "an": self.nav.anchor_message(now), "f": self.mission.free_at()}

    def _pass_on(self, kind: MsgType, body: dict[str, Any], now: float) -> None:
        """Send records that partly come from others, who may have made them too large."""
        try:
            self.radio.send(kind, body, now)
        except PacketError as exc:
            log.warning("%s: %s not sent: %s", self.id, kind.name, exc)

    def _publish(self, frame: SensorFrame) -> None:
        now, cfg = frame.time, self.cfg.communication
        versions = {v.id: v.version for v in self.views.values() if v.link is not Link.LOST}
        # Claims and acknowledgements go out at once; waiting for the timer would slow everyone.
        urgent = self.nav.book.changed or versions != self._acknowledged
        if self.radio.due(MsgType.STATE, cfg.state_hz, now, force=urgent):
            self._acknowledged = versions
            self.radio.send(MsgType.STATE, {
                "p": tuple(self.pose),
                "v": frame.odometry.v,
                "e": round(self.localizer.xy_std, 4),
                "b": round(frame.battery_soc, 4),
                "s": self.state.value,
                "i": self.isolated,
                "k": {v.id: (v.boot, v.version) for v in self.views.values()
                      if v.link is not Link.LOST},
                "w": self.nav.waiting_on(now),
                "ws": self.nav.wait_score,
                "cy": now < self.nav.cannot_yield_until,
                "pk": self.parked,
                "a": self.mission.available,
                "r": round(self.risk, 3),
                **(self._for_coordinator(now) if self.cfg.coordination.central else {}),
                **self.nav.book.body(),
            }, now)
        if self.radio.due(MsgType.INTENT, cfg.intent_hz, now):
            slots = [
                (c.x, c.y, math.floor((a - now) * 10), math.ceil((b - now) * 10))
                for c, a, b in self.nav.forecast(now)
            ]
            self.radio.send(MsgType.INTENT, {"u": self.nav.urgency, "r": slots}, now)
        if self.radio.due(MsgType.TASKS, cfg.tasks_hz, now, force=self.mission.changed):
            self._pass_on(MsgType.TASKS, self.mission.body(now), now)
            self.mission.changed = False  # an emergency stop keeps the mission from doing this
        if self.rules.version and self.radio.due(MsgType.RULES, 1.0, now):
            self._pass_on(MsgType.RULES, self.rules.body(), now)
        self._cleared = {c: t for c, t in self._cleared.items() if now - t < 5.0}
        if (self.perception.blocked or self._cleared) and self.radio.due(MsgType.HAZARD, 1.0, now):
            self.radio.send(MsgType.HAZARD, {
                "b": [tuple(c) for c in sorted(self.perception.blocked)],
                "c": [tuple(c) for c in sorted(self._cleared)],
            }, now)


def _velocity(pose: Pose, v: float) -> tuple[float, float]:
    return v * math.cos(pose.theta), v * math.sin(pose.theta)
