"""Builds a picture of the fleet from the robots' own broadcasts.

Two sources are kept apart on purpose:

* what the robots *say* (their UDP packets) drives the map, states, tasks and explanations;
* what is *true* (the simulator's feed) is used for the metrics and the digital-twin comparison.
  With real robots this second source does not exist.
"""

from __future__ import annotations

import json
import math
import time
from collections import deque
from typing import Any

from backend.agents.site_rules import SiteRules
from backend.communication.codec import MsgType, Packet
from backend.communication.peers import Link
from backend.communication.radio import Radio
from backend.core.config import Config
from backend.core.types import Cell
from backend.core.untrusted import number, whole
from backend.environment.layout import WarehouseLayout
from backend.task_allocation.source import NAME as SOURCE
from backend.task_allocation.tasks import Status, TaskBook

NAME = "OPERATOR"
HEAT_HALF_LIFE = 60.0   # seconds after which a robot's trace on the heatmap has halved
ALERTS = {
    "deadlock": "warning", "retreat": "warning", "peer_lost": "warning", "isolated": "serious",
    "task_stranded": "serious", "task_reopened": "warning", "load_missing": "serious",
    "no_route": "warning", "charge_emergency": "serious", "stopped": "critical",
    "task_unreachable": "warning", "shield_stop": "warning",
}


class FleetView:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.layout = WarehouseLayout(cfg.warehouse)
        self.restart(None)

    def restart(self, run: int | None) -> None:
        """Forget everything, because a new run began."""
        self.run = run
        self.radio = Radio(NAME, self.cfg.communication, time.time_ns() // 1_000_000)
        self.book = TaskBook()
        self.states: dict[str, dict[str, Any]] = {}
        self.intents: dict[str, tuple[int, list[tuple[int, int, float, float]]]] = {}
        self.reports: dict[str, dict[str, Any]] = {}
        self.hazards: dict[Cell, float] = {}
        self.seen_rules: dict[str, SiteRules] = {}
        self.decisions: deque[dict[str, Any]] = deque(maxlen=300)
        self.heat: dict[Cell, float] = {}
        self.history: deque[dict[str, Any]] = deque(maxlen=900)
        self.busy_time = self.robot_time = 0.0
        self.received = 0
        self.bytes = 0
        # Grows across restarts of this program: pages ask for numbers above the last they saw.
        self._count = time.time_ns() // 1_000_000
        self._last_heat = self._last_history = 0.0

    # -- what the robots say -------------------------------------------------------------------

    def hear(self, packets: list[bytes], now: float) -> None:
        self.received += len(packets)
        self.bytes += sum(len(p) for p in packets)
        for packet in self.radio.receive(packets, now):
            try:
                self._use(packet, now)
            except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
                self.radio.peers.stats.malformed += 1
        self.radio.peers.refresh(now)

    def _use(self, packet: Packet, now: float) -> None:
        body, robot = packet.body, packet.sender
        if packet.type is MsgType.STATE:
            self._try(self.states, robot, body, now)
        elif packet.type is MsgType.INTENT:
            slots = [(whole(x), whole(y), now + number(a) / 10, now + number(b) / 10)
                     for x, y, a, b in body["r"]]
            self.intents[robot] = (number(body["u"]), slots)
        elif packet.type is MsgType.TASKS:
            for row in body["t"]:
                self.book.put_row(row, now)
        elif packet.type is MsgType.HAZARD:
            for x, y in body["b"]:
                self.hazards[Cell(whole(x), whole(y))] = now
            for x, y in body["c"]:
                self.hazards.pop(Cell(x, y), None)
        elif packet.type is MsgType.RULES:
            self.seen_rules[robot] = SiteRules.parse(body)
        elif packet.type is MsgType.REPORT:
            if "d" in body:
                at, rule, text = body["d"]
                self._count += 1
                self.decisions.append({
                    "id": self._count, "time": number(at), "robot": robot, "rule": str(rule),
                    "text": str(text), "level": ALERTS.get(rule, "info"),
                })
            else:
                if "n" in body and [number(v) for v in body["n"]] and len(body["n"]) != 5:
                    raise ValueError("a report has five counters")
                self._try(self.reports, robot, body, now)

    def _try(self, table: dict[str, dict[str, Any]], robot: str, body: Any, now: float) -> None:
        """Store a body only if a snapshot can be made with it. Otherwise one faulty robot could
        stop the picture for the whole fleet."""
        old = table.get(robot)
        table[robot] = body
        try:
            if robot in self.states:
                number(body.get("v", 0))
                json.dumps(self._robot(robot, now, {}), allow_nan=False)
        except Exception:
            if old is None:
                del table[robot]
            else:
                table[robot] = old
            raise

    def link(self, robot: str) -> str:
        peer = self.radio.peers.peers.get(robot)
        return peer.link.name if peer is not None else "UNKNOWN"

    # -- derived data --------------------------------------------------------------------------

    def advance(self, now: float, truth: dict[str, Any]) -> None:
        """Update the heatmap, utilization and history. ``now`` is simulated time, so a pause
        changes nothing."""
        dt = now - self._last_heat
        if dt >= 0.5:
            self._last_heat = now
            fade = 0.5 ** (dt / HEAT_HALF_LIFE)
            self.heat = {c: h * fade for c, h in self.heat.items() if h * fade > 0.05}
            for robot, state in self.states.items():
                if self.link(robot) == Link.LOST.name:
                    continue
                cell = self.layout.cell_at(state["p"][0], state["p"][1])
                if not state["pk"]:  # parked robots are not traffic
                    self.heat[cell] = self.heat.get(cell, 0.0) + dt
                phase = self.reports.get(robot, {}).get("ph", "idle")
                self.robot_time += dt
                self.busy_time += dt * (phase in (
                    "to pickup", "picking", "to drop", "dropping"))
            self.hazards = {c: t for c, t in self.hazards.items() if now - t < 5.0}
        if now - self._last_history >= 2.0:
            self._last_history = now
            totals = self.totals(truth)
            self.history.append({"time": round(now), **{k: totals[k] for k in (
                "completed", "distance_m", "energy_wh", "reroutes", "utilization", "near_misses")}})

    def totals(self, truth: dict[str, Any]) -> dict[str, Any]:
        numbers = [r.get("n", [0, 0, 0, 0, 0.0]) for r in self.reports.values()]
        robots = truth.get("robots", {}).values()
        counts = truth.get("counts", {})
        deadlocks = sum(n[2] for n in numbers)
        now = truth.get("time", 0.0)
        return {
            "completed": truth.get("completed", 0), "announced": truth.get("announced", 0),
            "mean_s": truth.get("mean_s", 0.0),
            "distance_m": round(sum(r[7] for r in robots), 1),
            "energy_wh": round(sum(r[8] for r in robots), 1),
            "reroutes": sum(n[1] for n in numbers), "deadlocks": deadlocks,
            "retreats": sum(n[3] for n in numbers),
            "recovery_s": round(sum(n[4] for n in numbers) / deadlocks, 1) if deadlocks else 0.0,
            "collisions": sum(counts.get(k, 0) for k in (
                "robot_collision", "rack_collision", "obstacle_collision")),
            "near_misses": counts.get("near_miss", 0),
            "utilization": round(self.busy_time / self.robot_time, 3) if self.robot_time else 0.0,
            "throughput": round(3600 * truth.get("completed", 0) / now, 1) if now > 1 else 0.0,
        }

    def _robot(self, robot: str, now: float, truth: dict[str, Any]) -> dict[str, Any]:
        state, report = self.states[robot], self.reports.get(robot, {})
        link, real = self.link(robot), truth.get("robots", {}).get(robot)
        urgency, slots = self.intents.get(robot, (0, []))
        name = "OFFLINE" if link == Link.LOST.name else state["s"]
        held = [c[0] for c in state["c"] if c[3]]
        out = {
            "id": robot, "x": round(state["p"][0], 3), "y": round(state["p"][1], 3),
            "theta": round(state["p"][2], 3), "v": round(state["v"], 2), "state": name,
            "link": link, "battery": state["b"], "risk": state["r"], "parked": state["pk"],
            "waiting_on": list(state["w"]), "holds": held, "urgency": urgency,
            "path": [[x, y, round(a - now, 1)] for x, y, a, b in slots if b > now],
            "phase": report.get("ph", ""), "task": report.get("t"), "next": report.get("f"),
            "charger": report.get("ch"), "goal": report.get("g"), "load": report.get("it"),
            "conflicts": [list(c) for c in report.get("c", [])],
            "lost_peers": list(report.get("l", [])), "cpu": report.get("cpu"),
            "memory_mb": report.get("mem"), "step_ms": report.get("ms"),
        }
        if real is not None:  # how far the robot's belief is from the truth
            out["twin_error"] = round(math.hypot(real[0] - out["x"], real[1] - out["y"]), 3)
            out["truth"] = [real[0], real[1], real[2]]
            out["failed"] = real[5]
        return out

    def _crowding(self, now: float) -> dict[str, float]:
        """Share of each zone's capacity that robots have announced to use within 15 s."""
        users: dict[str, set[str]] = {}
        for robot, (_, slots) in self.intents.items():
            if self.link(robot) == Link.LOST.name:
                continue
            for x, y, _, until in slots:
                zone = self.layout.zone_at(Cell(x, y))
                if zone is not None and until > now:
                    users.setdefault(zone.id, set()).add(robot)
        return {z: round(len(r) / max(1.0, len(self.layout.zones[z].cells) / 4), 2)
                for z, r in users.items() if len(r) > 1}

    def snapshot(self, now: float, truth: dict[str, Any], rules: SiteRules) -> dict[str, Any]:
        robots = [r for r in sorted(self.states) if r not in (SOURCE, NAME)]
        tasks = sorted(self.book.tasks.values(), key=lambda t: (t.status is Status.DONE, t.id))
        return {
            "time": round(now, 2), "setup": truth.get("setup"), "paused": truth.get("paused"),
            "robots": [self._robot(r, now, truth) for r in robots],
            "tasks": [{
                "id": t.id, "pickup": list(t.pickup), "drop": list(t.drop), "mass": t.mass,
                "status": t.status.name, "owner": t.owner, "age": round(now - t.released),
            } for t in tasks[:80]],
            "hazards": [list(c) for c in sorted(self.hazards)],
            "blocked": truth.get("blocked", []), "people": truth.get("people", []),
            "loss": truth.get("loss", 0.0), "dead_zones": truth.get("dead_zones", {}),
            "radio_off": truth.get("radio_off", []),
            "heat": [[c.x, c.y, round(h, 2)] for c, h in self.heat.items()],
            "crowding": self._crowding(now), "metrics": self.totals(truth),
            "rules": {"stop": rules.stop, "zones": {n: [list(c) for c in sorted(cells)]
                                                    for n, cells in rules.zones},
                      "obeyed_by": sorted(r for r, seen in self.seen_rules.items()
                                          if seen.version == rules.version)},
            "network": {"packets": self.received, "bytes": self.bytes,
                        "stale": self.radio.peers.stats.old + self.radio.peers.stats.late,
                        "malformed": self.radio.peers.stats.malformed},
        }
