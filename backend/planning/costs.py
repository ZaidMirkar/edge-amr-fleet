"""Travel-time model shared by all planners, so that every algorithm optimizes the same thing."""

from __future__ import annotations

from collections.abc import Mapping, Set

from backend.core.config import PlanningConfig
from backend.core.types import Cell
from backend.environment.layout import WarehouseLayout, ZoneKind

EAST, NORTH, WEST, SOUTH = range(4)
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def direction(a: Cell, b: Cell) -> int:
    return DIRS.index((b.x - a.x, b.y - a.y))


class LaneRules:
    """Keep-right convention: in lanes at least two cells wide, each half prefers one direction.

    It is a preference with a small time penalty, not a ban, so a robot can still pass a blockage.
    """

    def __init__(self, layout: WarehouseLayout) -> None:
        self._against: set[tuple[Cell, int]] = set()
        for zone in layout.zones.values():
            corner = zone.id.endswith(("-W", "-E")) and zone.kind is ZoneKind.INTERSECTION
            if corner or zone.kind in (ZoneKind.AISLE, ZoneKind.BAY):
                continue
            vertical = zone.kind is ZoneKind.SIDE_LANE
            axis = [c.x if vertical else c.y for c in zone.cells]
            low, high = min(axis), max(axis)
            if low == high:
                continue
            for cell, value in zip(zone.cells, axis, strict=True):
                lower_half = value - low < (high - low + 1) / 2
                if vertical:
                    self._against.add((cell, NORTH if lower_half else SOUTH))
                else:
                    self._against.add((cell, WEST if lower_half else EAST))

    def against(self, cell: Cell, heading: int) -> bool:
        return (cell, heading) in self._against


class CostModel:
    """``blocked`` cells are impassable. ``crowding`` maps a zone ID to a factor of at least 1."""

    def __init__(
        self, layout: WarehouseLayout, cfg: PlanningConfig, rules: LaneRules,
        blocked: Set[Cell] = frozenset(), crowding: Mapping[str, float] | None = None,
    ) -> None:
        self.layout, self.cfg, self.rules = layout, cfg, rules
        self.blocked = blocked
        self.crowding = crowding or {}

    def passable(self, cell: Cell) -> bool:
        return self.layout.is_free(cell) and cell not in self.blocked

    def turn_time(self, old: int | None, new: int) -> float:
        """Time to stop, turn and get going again."""
        if old is None or old == new:
            return 0.0
        return self.cfg.uturn_time if (old - new) % 4 == 2 else self.cfg.turn_time

    def move_time(self) -> float:
        return self.cfg.cell_time

    def penalty(self, cell: Cell, heading: int) -> float:
        """Extra cost, in seconds, that is not actual travel time."""
        extra = self.cfg.wrong_way_penalty if self.rules.against(cell, heading) else 0.0
        zone = self.layout.zone_at(cell)
        if zone is not None and self.crowding:
            extra += self.cfg.cell_time * (self.crowding.get(zone.id, 1.0) - 1.0)
        return extra
