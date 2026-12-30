"""Records why a robot did something.

Each record holds the rule that fired and the values it used. The sentence is generated from the
record, so the explanation cannot disagree with the actual reason.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

TEMPLATES: Mapping[str, str] = {
    "peer_lost": "{robot} lost contact with {peer} after {silence:.0f} s of silence.",
    "peer_found": "{robot} is in contact with {peer}.",
    "reroute_blocked": "{robot} rerouted because cell {cell} in {zone} is blocked.",
    "reroute_traffic": "{robot} chose a new route to {goal} because of traffic from {peers}; "
                       "expected gain {gain:.0f} s.",
    "reroute_conflict": "{robot} chose a new route to {goal} because its old one can no longer be "
                        "timed around the announced paths of {peers}.",
    "reroute_around": "{robot} chose a new route to {goal} around {peers}.",
    "reroute_timeout": "{robot} rerouted after waiting {waited:.0f} s for {peers}.",
    "priority_lost": "{robot} is waiting because {peer} has priority for {resource} "
                     "(score {theirs} against {mine}, ties go to the first ID).",
    "deadlock": "{robot} detected a deadlock between {members}; {victim} backs away because it has "
                "the weakest claim.",
    "retreat": "{robot} moved aside to {cell} to let {peers} pass.",
    "no_route": "{robot} cannot reach {goal}: every route is blocked.",
    "isolated": "{robot} hears nobody. It continues on sight at {speed:.1f} m/s.",
    "reconnected": "{robot} is back in contact and resumed coordinated driving.",
    "task_won": "{robot} was assigned {task} because it has the lowest estimated completion time "
                "({eta:.0f} s, against {rivals} other bids).",
    "task_unrivalled": "{robot} was assigned {task} because no other robot was bidding for it "
                       "(completion in {eta:.0f} s).",
    "task_nearest": "{robot} was assigned {task} because it is the nearest idle robot "
                    "(completion in {eta:.0f} s).",
    "task_yielded": "{robot} gave up {task}: the shared record now names {other}.",
    "task_reopened": "{robot} put {task} back on offer because {peer} has been silent too long.",
    "task_forgotten": "{robot} put {task} back on offer: it was assigned before this robot "
                      "restarted.",
    "task_stranded": "{robot} marked {task} as stranded: the load is on {peer}, which is silent.",
    "task_unreachable": "{robot} gave {task} back because its pickup cannot be reached.",
    "load_missing": "{robot} found no load for {task} at the pickup.",
    "drop_diverted": "{robot} takes {task} to {station} because its drop station is blocked.",
    "resumed": "{robot} found {task} on board and continues the delivery.",
    "charge_low": "{robot} goes to {charger} because its battery is at {soc:.0f}%, too low for "
                  "the work on offer.",
    "charge_emergency": "{robot} dropped its unstarted work and goes to {charger}: battery at "
                        "{soc:.0f}% is only just enough to get there.",
    "charge_done": "{robot} stopped charging at {soc:.0f}%.",
    "stopped": "{robot} stops because the operator pressed the emergency stop.",
    "released": "{robot} continues: the emergency stop was released.",
    "zones": "{robot} now avoids these restricted zones: {names}.",
    "shield_stop": "{robot} stopped because something is {gap:.1f} m ahead of it.",
}


@dataclass(frozen=True)
class Decision:
    time: float
    robot: str
    rule: str
    values: Mapping[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return TEMPLATES[self.rule].format(robot=self.robot, **self.values)


class DecisionLog:
    def __init__(self, robot_id: str, keep: int = 200) -> None:
        self.robot_id = robot_id
        self.recent: deque[Decision] = deque(maxlen=keep)
        self._unsent: deque[Decision] = deque(maxlen=keep)  # nobody may be listening
        self.counts: dict[str, int] = {}

    def add(self, time: float, rule: str, **values: Any) -> Decision:
        """Record a decision. Raises if the rule is unknown or a value is missing."""
        decision = Decision(time, self.robot_id, rule, values)
        _ = decision.text
        self.recent.append(decision)
        self._unsent.append(decision)
        self.counts[rule] = self.counts.get(rule, 0) + 1
        return decision

    def drain(self) -> list[Decision]:
        """Decisions added since the last call, at most the newest ``keep``."""
        out = list(self._unsent)
        self._unsent.clear()
        return out
