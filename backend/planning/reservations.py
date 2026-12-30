"""Who will be in which cell, and when, as far as this robot has been told."""

from __future__ import annotations

from dataclasses import dataclass

from backend.core.types import Cell

FOREVER = 1e9


@dataclass(frozen=True, slots=True)
class Slot:
    start: float
    end: float
    owner: str


class ReservationTable:
    """Built fresh for each planning run from the peers' latest messages."""

    def __init__(self) -> None:
        self._slots: dict[Cell, list[Slot]] = {}
        self._free: dict[Cell, list[tuple[float, float]]] = {}

    def add(self, cell: Cell, start: float, end: float, owner: str) -> None:
        self._slots.setdefault(cell, []).append(Slot(start, end, owner))
        self._free.pop(cell, None)

    def without(self, owner: str) -> ReservationTable:
        """A copy that ignores one robot's own reservations."""
        out = ReservationTable()
        for cell, slots in self._slots.items():
            kept = [s for s in slots if s.owner != owner]
            if kept:
                out._slots[cell] = kept
        return out

    def free_intervals(self, cell: Cell) -> list[tuple[float, float]]:
        """Gaps between reservations, in time order."""
        cached = self._free.get(cell)
        if cached is not None:
            return cached
        gaps, clock = [], -FOREVER
        for slot in sorted(self._slots.get(cell, ()), key=lambda s: s.start):
            if slot.start > clock:
                gaps.append((clock, slot.start))
            clock = max(clock, slot.end)
        if clock < FOREVER:
            gaps.append((clock, FOREVER))
        self._free[cell] = gaps
        return gaps

    def conflicts(self, cell: Cell, start: float, end: float) -> list[Slot]:
        return [s for s in self._slots.get(cell, ()) if s.start < end and start < s.end]
