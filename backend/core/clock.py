"""Time sources. Agents receive a Clock, so the same code runs in simulated or real time."""

from __future__ import annotations

import time
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float:
        """Seconds since an arbitrary start. Never goes backwards."""
        ...


class VirtualClock:
    """Simulated time, counted in whole ticks so rounding errors cannot build up."""

    def __init__(self, hz: int) -> None:
        if hz <= 0:
            raise ValueError("hz must be positive")
        self.hz = hz
        self.ticks = 0

    def advance(self) -> None:
        self.ticks += 1

    def now(self) -> float:
        return self.ticks / self.hz


class WallClock:
    """Real time. ``perf_counter``, because ``monotonic`` moves in steps of 16 ms on Windows."""

    def __init__(self) -> None:
        self._start = time.perf_counter()

    def now(self) -> float:
        return time.perf_counter() - self._start
