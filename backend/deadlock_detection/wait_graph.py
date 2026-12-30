"""Finds circular waiting in the graph "robot a waits for robot b"."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from backend.collision_avoidance.right_of_way import outranks


def find_cycle(waits: Mapping[str, Iterable[str]], start: str) -> list[str] | None:
    """A shortest cycle through ``start``, or None. Breadth-first search, O(V + E)."""
    parent: dict[str, str] = {}
    frontier = [start]
    while frontier:
        following = []
        for robot in frontier:
            for other in sorted(waits.get(robot, ())):
                if other == start:
                    cycle = [robot]
                    while cycle[-1] != start:
                        cycle.append(parent[cycle[-1]])
                    return cycle[::-1]
                if other not in parent:
                    parent[other] = robot
                    following.append(other)
        frontier = following
    return None


def choose_victim(
    cycle: Iterable[str], scores: Mapping[str, int], unable: Iterable[str]
) -> str | None:
    """The member with the weakest claim that is able to back away. Every member gets the same
    answer from the same messages. None if nobody can move."""
    excluded = set(unable)
    candidates = [r for r in cycle if r not in excluded]
    if not candidates:
        return None
    weakest = candidates[0]
    for robot in candidates[1:]:
        if outranks((scores.get(weakest, 0), weakest), (scores.get(robot, 0), robot)):
            weakest = robot
    return weakest


class DeadlockMonitor:
    """Reports a cycle only after it has existed for ``confirm`` seconds without a break.

    Messages arrive at different times, so a momentary cycle may never have existed in reality.
    """

    def __init__(self, robot_id: str, confirm: float) -> None:
        self.robot_id = robot_id
        self.confirm = confirm
        self._members: frozenset[str] = frozenset()
        self._since = 0.0

    def update(self, waits: Mapping[str, Iterable[str]], now: float) -> list[str] | None:
        cycle = find_cycle(waits, self.robot_id)
        members = frozenset(cycle or ())
        if members != self._members:
            self._members, self._since = members, now
        if cycle is None or now - self._since < self.confirm:
            return None
        return cycle

    def reset(self, now: float) -> None:
        self._since = now
