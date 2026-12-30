"""Announces new jobs, as a warehouse management system would. It never decides who does them."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from backend.communication.codec import MsgType
from backend.communication.radio import Radio
from backend.core.config import CommConfig
from backend.task_allocation.tasks import Task, pack

NAME = "SOURCE"
REPEAT = 5.0  # seconds a job is repeated; afterwards the robots pass it on among themselves


class TaskSource:
    def __init__(
        self, cfg: CommConfig, spawn: Callable[[Task], None], boot: int = 0,
        key: bytes | None = None,
    ) -> None:
        self._spawn = spawn                  # puts the physical load at its pickup
        self._waiting: list[Task] = []       # not yet released
        self._radio = Radio(NAME, cfg, boot, key)
        self.announced: dict[str, Task] = {}

    def add(self, tasks: Iterable[Task]) -> None:
        self._waiting = sorted([*self._waiting, *tasks], key=lambda t: (t.released, t.id))

    @property
    def empty(self) -> bool:
        return not self._waiting

    def step(self, now: float) -> list[bytes]:
        """Release due jobs. Returns packets to broadcast."""
        while self._waiting and self._waiting[0].released <= now:
            task = self._waiting.pop(0)
            self._spawn(task)
            self.announced[task.id] = task
        if self._radio.due(MsgType.TASKS, 2.0, now):
            fresh = [t for t in self.announced.values() if now - t.released <= REPEAT]
            for i in range(0, len(fresh), 16):
                rows = [pack(t, now) for t in fresh[i:i + 16]]
                self._radio.send(MsgType.TASKS, {"t": rows}, now)
        return self._radio.drain()
