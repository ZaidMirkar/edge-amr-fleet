"""Task records that every robot keeps, and the rule for merging two versions of one record.

There is no master copy. Robots exchange records, and when two differ, ``merge`` picks one. The rule
gives the same result in any order and however often it is applied, so all robots end up with the
same record once they can talk again.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from enum import IntEnum
from typing import Any

from backend.core.types import Cell
from backend.core.untrusted import number, short, whole


class Status(IntEnum):
    OPEN = 0       # nobody has it
    ASSIGNED = 1   # a robot is on its way to the pickup
    CARRIED = 2    # the load is on a robot
    STRANDED = 3   # the load is stuck or missing; a person has to look
    DONE = 4


@dataclass(frozen=True)
class Task:
    id: str
    pickup: Cell
    drop: Cell
    mass: float
    released: float                # on this robot's clock
    deadline: float
    status: Status = Status.OPEN
    epoch: int = 0                 # increases whenever the task is put back on offer
    owner: str = ""
    bid: float = 0.0               # winning bid, in seconds until completion

    def precedence(self) -> tuple[int, int, int, float, tuple[int, ...]]:
        """Larger wins. Physical facts (carried, stranded, done) beat plans. Among plans a newer
        epoch wins, then an assignment beats an offer, then the lower bid, then the first ID."""
        fact = self.status if self.status >= Status.CARRIED else 0
        plan = int(self.status == Status.ASSIGNED)
        return int(fact), self.epoch, plan, -self.bid, tuple(-ord(c) for c in self.owner)


def merge(a: Task, b: Task) -> Task:
    if a.id != b.id:
        raise ValueError("cannot merge different tasks")
    return a if a.precedence() >= b.precedence() else b


class TaskBook:
    """One robot's view of all tasks."""

    def __init__(self) -> None:
        self.tasks: dict[str, Task] = {}
        self.first_seen: dict[str, float] = {}
        self._fresh: dict[str, float] = {}   # changed recently; sent first
        self._cursor = 0

    def put(self, task: Task, now: float) -> bool:
        """Merge a record. Returns whether our view changed."""
        old = self.tasks.get(task.id)
        if old is not None:
            # Times were converted between clocks on the way, so keep the ones we already have.
            task = replace(task, released=old.released, deadline=old.deadline)
            task = merge(old, task)
            if task == old:
                return False
        else:
            self.first_seen[task.id] = now
        self.tasks[task.id] = task
        self._fresh[task.id] = now
        return True

    def put_row(self, row: Sequence[Any], now: float) -> bool:
        """``put`` for a received row. Most rows repeat what we know, so check that first."""
        old = self.tasks.get(row[0])
        if old is not None and (old.status, old.epoch, old.owner, round(old.bid, 2)) == (
            row[8], row[9], row[10], row[11]
        ):
            return False
        return self.put(unpack(row, now), now)

    def with_status(self, *statuses: Status) -> list[Task]:
        return [t for t in self.tasks.values() if t.status in statuses]

    def owned_by(self, robot_id: str) -> list[Task]:
        return [t for t in self.with_status(Status.ASSIGNED, Status.CARRIED) if t.owner == robot_id]

    def batch(self, now: float, own: str, limit: int = 16) -> list[Task]:
        """Records for the next message: recent changes, our own tasks, then a rotating selection
        of the rest, so that everything is eventually repeated."""
        self._fresh = {k: t for k, t in self._fresh.items() if now - t < 3.0}
        chosen = dict.fromkeys(sorted(self._fresh, key=lambda k: -self._fresh[k])[:limit - 4])
        chosen.update(dict.fromkeys(t.id for t in self.owned_by(own)))
        names = list(self.tasks)
        for _ in range(len(names)):
            if len(chosen) >= limit:
                break
            self._cursor = (self._cursor + 1) % len(names)
            chosen.setdefault(names[self._cursor])
        return [self.tasks[k] for k in list(chosen)[:limit]]


def pack(task: Task, now: float) -> tuple[Any, ...]:
    """Times are sent relative to now, so that robots need not share a clock."""
    return (task.id, *task.pickup, *task.drop, task.mass, round(now - task.released, 1),
            round(task.deadline - now, 1), int(task.status), task.epoch, task.owner,
            round(task.bid, 2))


def unpack(row: Iterable[Any], now: float) -> Task:
    name, px, py, dx, dy, mass, age, left, status, epoch, owner, bid = row
    return Task(short(name), Cell(whole(px), whole(py)), Cell(whole(dx), whole(dy)),
                float(number(mass)), now - number(age), now + number(left),
                Status(status), whole(epoch), short(owner), float(number(bid)))
