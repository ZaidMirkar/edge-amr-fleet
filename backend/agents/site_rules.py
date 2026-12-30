"""Rules set by the operator: the emergency stop and restricted zones.

An operator is a person, not a coordinator: these rules say where robots may be, never what they
should do. Robots repeat the newest version to each other, so it also reaches a robot that the
operator's own radio cannot.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.core.types import Cell


@dataclass(frozen=True)
class SiteRules:
    version: int = 0        # milliseconds since 1970 when the operator changed something
    stop: bool = False
    zones: tuple[tuple[str, frozenset[Cell]], ...] = ()

    def body(self) -> dict[str, Any]:
        return {"v": self.version, "s": self.stop,
                "z": [(name, sorted(tuple(c) for c in cells)) for name, cells in self.zones]}

    @staticmethod
    def parse(body: Mapping[str, Any]) -> SiteRules:
        zones = tuple((str(n), frozenset(Cell(int(x), int(y)) for x, y in cells))
                      for n, cells in body["z"])
        return SiteRules(int(body["v"]), bool(body["s"]), zones)

    def closed_for(self, here: Cell) -> set[Cell]:
        """Cells we must not enter. A robot caught inside a zone may still drive out of it."""
        out: set[Cell] = set()
        for _, cells in self.zones:
            if here not in cells:
                out |= cells
        return out


def zone_map(zones: Mapping[str, Iterable[Cell]]) -> tuple[tuple[str, frozenset[Cell]], ...]:
    return tuple((name, frozenset(cells)) for name, cells in sorted(zones.items()))
