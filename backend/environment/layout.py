"""Static warehouse map, generated from ``WarehouseConfig``.

South to north the map is: bays, cross aisle, rack block A, cross aisle, rack block B, ...,
cross aisle, bays. Side lanes run along the west and east edges. Every robot may hold this map,
because a real fleet is also given a floor plan.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum

import numpy as np

from backend.core.config import ConfigError, WarehouseConfig
from backend.core.types import BoolArray, Cell


class ZoneKind(Enum):
    AISLE = "aisle"                # one robot wide, between racks
    INTERSECTION = "intersection"  # where an aisle or side lane meets a cross aisle
    CROSS_AISLE = "cross_aisle"
    SIDE_LANE = "side_lane"
    BAY = "bay"


class StationKind(Enum):
    DROP = "drop"
    CHARGER = "charger"
    LOADING = "loading"
    PARKING = "parking"


@dataclass(frozen=True)
class Zone:
    id: str
    kind: ZoneKind
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Station:
    id: str
    kind: StationKind
    cell: Cell


_STATION_PREFIX = {
    StationKind.DROP: "DR",
    StationKind.CHARGER: "CH",
    StationKind.LOADING: "LD",
    StationKind.PARKING: "PK",
}


def _spread(items: list[Cell], count: int) -> list[Cell]:
    """Pick ``count`` items spaced evenly along the list."""
    return [items[int((i + 0.5) * len(items) / count)] for i in range(count)]


class WarehouseLayout:
    """Immutable grid map with named zones and stations."""

    def __init__(self, cfg: WarehouseConfig) -> None:
        self.cfg = cfg
        self.cell_size = cfg.cell_size
        self.width = 2 * cfg.side_lane_width + cfg.aisles + cfg.rack_width * (cfg.aisles + 1)
        self.height = (
            2 + cfg.rack_blocks * cfg.rack_depth + (cfg.rack_blocks + 1) * cfg.cross_aisle_width
        )
        pitch = cfg.rack_width + 1
        self.aisle_columns = tuple(
            cfg.side_lane_width + cfg.rack_width + i * pitch for i in range(cfg.aisles)
        )
        blocked = np.ones((self.width, self.height), dtype=np.bool_)
        self.zones: dict[str, Zone] = {}
        self._zone_of: dict[Cell, Zone] = {}
        self._build_lanes(blocked)
        self.stations = self._build_bays(blocked)
        blocked.setflags(write=False)
        self.blocked: BoolArray = blocked
        self.storage_cells = tuple(
            c for z in self.zones.values() if z.kind is ZoneKind.AISLE for c in z.cells
        )
        self._station_at = {s.cell: s for s in self.stations.values()}

    # -- construction ------------------------------------------------------------------------

    def _add_zone(
        self, zone_id: str, kind: ZoneKind, xs: range, ys: range, blocked: BoolArray
    ) -> None:
        cells = tuple(Cell(x, y) for x in xs for y in ys)
        zone = Zone(zone_id, kind, cells)
        self.zones[zone_id] = zone
        for cell in cells:
            blocked[cell] = False
            self._zone_of[cell] = zone

    def _build_lanes(self, blocked: BoolArray) -> None:
        cfg = self.cfg
        west = range(0, cfg.side_lane_width)
        east = range(self.width - cfg.side_lane_width, self.width)
        band = cfg.cross_aisle_width + cfg.rack_depth
        for k in range(cfg.rack_blocks + 1):
            ys = range(1 + k * band, 1 + k * band + cfg.cross_aisle_width)
            self._add_zone(f"X{k}-W", ZoneKind.INTERSECTION, west, ys, blocked)
            self._add_zone(f"X{k}-E", ZoneKind.INTERSECTION, east, ys, blocked)
            start = west.stop
            for i, column in enumerate(self.aisle_columns, start=1):
                self._add_zone(f"C{k}-{i}", ZoneKind.CROSS_AISLE, range(start, column), ys, blocked)
                mouth = range(column, column + 1)
                self._add_zone(f"X{k}-{i}", ZoneKind.INTERSECTION, mouth, ys, blocked)
                start = column + 1
            last = f"C{k}-{cfg.aisles + 1}"
            self._add_zone(last, ZoneKind.CROSS_AISLE, range(start, east.start), ys, blocked)
        for b in range(cfg.rack_blocks):
            letter = chr(ord("A") + b)
            y0 = 1 + b * band + cfg.cross_aisle_width
            ys = range(y0, y0 + cfg.rack_depth)
            self._add_zone(f"{letter}-W", ZoneKind.SIDE_LANE, west, ys, blocked)
            self._add_zone(f"{letter}-E", ZoneKind.SIDE_LANE, east, ys, blocked)
            for i, column in enumerate(self.aisle_columns, start=1):
                cells = range(column, column + 1)
                self._add_zone(f"{letter}{i}", ZoneKind.AISLE, cells, ys, blocked)

    def _build_bays(self, blocked: BoolArray) -> dict[str, Station]:
        """Cut bays into the south and north walls, one every second cell."""
        cfg = self.cfg
        south = [Cell(x, 0) for x in range(1, self.width - 1, 2)]
        north = [Cell(x, self.height - 1) for x in range(1, self.width - 1, 2)]
        if cfg.drop_stations + cfg.chargers > len(south) or cfg.loading_stations > len(north):
            raise ConfigError(f"too many stations: each wall has {len(south)} bays")
        drops = _spread(south, cfg.drop_stations)
        chargers = _spread([c for c in south if c not in drops], cfg.chargers)
        loading = _spread(north, cfg.loading_stations)
        used = {*drops, *chargers, *loading}
        parking = [c for c in north + south if c not in used]
        stations: dict[str, Station] = {}
        groups = (
            (StationKind.DROP, drops),
            (StationKind.CHARGER, chargers),
            (StationKind.LOADING, loading),
            (StationKind.PARKING, parking),
        )
        for kind, cells in groups:
            for i, cell in enumerate(cells, start=1):
                station = Station(f"{_STATION_PREFIX[kind]}{i}", kind, cell)
                stations[station.id] = station
                self._add_zone(
                    station.id, ZoneKind.BAY, range(cell.x, cell.x + 1),
                    range(cell.y, cell.y + 1), blocked,
                )
        return stations

    # -- queries -----------------------------------------------------------------------------

    def in_bounds(self, cell: Cell) -> bool:
        return 0 <= cell.x < self.width and 0 <= cell.y < self.height

    def is_free(self, cell: Cell) -> bool:
        return self.in_bounds(cell) and not self.blocked[cell]

    def neighbours(self, cell: Cell) -> Iterator[Cell]:
        """Free cells to the east, north, west and south, always in that order."""
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nxt = Cell(cell.x + dx, cell.y + dy)
            if self.is_free(nxt):
                yield nxt

    def cell_at(self, x: float, y: float) -> Cell:
        return Cell(int(x // self.cell_size), int(y // self.cell_size))

    def centre(self, cell: Cell) -> tuple[float, float]:
        return (cell.x + 0.5) * self.cell_size, (cell.y + 0.5) * self.cell_size

    def zone_at(self, cell: Cell) -> Zone | None:
        """Zone containing the cell, or None for racks and walls."""
        return self._zone_of.get(cell)

    def station_at(self, cell: Cell) -> Station | None:
        return self._station_at.get(cell)

    def stations_of(self, kind: StationKind) -> list[Station]:
        return [s for s in self.stations.values() if s.kind is kind]

    def has_marker(self, cell: Cell) -> bool:
        return self.is_free(cell) and (cell.x + cell.y) % self.cfg.marker_spacing == 0

    def ascii(self) -> str:
        """Text map, north at the top. ``#`` rack or wall, ``.`` lane, letters are stations."""
        letters = {
            StationKind.DROP: "D", StationKind.CHARGER: "C",
            StationKind.LOADING: "L", StationKind.PARKING: "p",
        }
        rows = []
        for y in reversed(range(self.height)):
            row = ""
            for x in range(self.width):
                station = self.station_at(Cell(x, y))
                row += letters[station.kind] if station else "#" if self.blocked[x, y] else "."
            rows.append(row)
        return "\n".join(rows)
