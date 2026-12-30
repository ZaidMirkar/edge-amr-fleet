"""Turns lidar scans into a local picture of what is not on the floor plan."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from backend.core.types import BoolArray, Cell, FloatArray, Pose, RangeScan
from backend.environment.layout import WarehouseLayout

STATIC_MARGIN = 0.12  # a return this close to a rack or wall is taken to be that rack or wall
MIN_POINTS = 2


class Perception:
    """Keeps the newest scan in world coordinates and a map of confirmed blocked cells.

    A cell is confirmed after an unknown object has stayed in it for ``confirm`` seconds, so a
    person walking past does not close an aisle. It reopens once the lidar sees through it.
    """

    def __init__(self, layout: WarehouseLayout, confirm: float, scan_hz: int) -> None:
        self.layout = layout
        self._needed = max(1, round(confirm * scan_hz))
        self._padded: BoolArray = np.pad(layout.blocked, 1, constant_values=True)
        self._evidence: dict[Cell, int] = {}
        self.blocked: set[Cell] = set()
        self.points: FloatArray = np.empty((0, 2))
        self.foreign: BoolArray = np.empty(0, dtype=np.bool_)

    def update(
        self, pose: Pose, scan: RangeScan, peers: Sequence[tuple[float, float]] = (),
        peer_radius: float = 0.6,
    ) -> bool:
        """Process one scan. ``peers`` are positions of robots known from messages; returns near
        them are not treated as blockages. Returns True if the set of blocked cells changed."""
        angles = scan.angles + pose.theta
        dirs = np.column_stack((np.cos(angles), np.sin(angles)))
        hit = scan.ranges < scan.max_range
        origin = np.array([pose.x, pose.y])
        self.points = origin + dirs[hit] * scan.ranges[hit, None]
        self.foreign = ~self._near_static(self.points)

        unknown = self.points[self.foreign]
        unknown_dirs = dirs[hit][self.foreign]
        for x, y in peers:
            keep = np.hypot(unknown[:, 0] - x, unknown[:, 1] - y) > peer_radius
            unknown, unknown_dirs = unknown[keep], unknown_dirs[keep]
        return self._update_cells(pose, scan, unknown + 0.1 * unknown_dirs)

    def _near_static(self, points: FloatArray) -> BoolArray:
        size, near = self.layout.cell_size, np.zeros(len(points), dtype=np.bool_)
        for dx in (-STATIC_MARGIN, 0.0, STATIC_MARGIN):
            for dy in (-STATIC_MARGIN, 0.0, STATIC_MARGIN):
                ix = np.floor((points[:, 0] + dx) / size).astype(int) + 1
                iy = np.floor((points[:, 1] + dy) / size).astype(int) + 1
                ix = np.clip(ix, 0, self._padded.shape[0] - 1)
                iy = np.clip(iy, 0, self._padded.shape[1] - 1)
                near |= self._padded[ix, iy]
        return near

    def _update_cells(self, pose: Pose, scan: RangeScan, unknown: FloatArray) -> bool:
        size = self.layout.cell_size
        counts: dict[Cell, int] = {}
        for x, y in unknown:
            cell = Cell(int(x // size), int(y // size))
            counts[cell] = counts.get(cell, 0) + 1
        changed = False
        seen = {c for c, n in counts.items() if n >= MIN_POINTS and self.layout.is_free(c)}
        for cell in seen:
            level = min(self._needed, self._evidence.get(cell, 0) + 1)
            self._evidence[cell] = level
            if level >= self._needed and cell not in self.blocked:
                self.blocked.add(cell)
                changed = True
        for cell in list(self._evidence):
            if cell in counts or not self.sees_through(pose, scan, cell):
                continue
            self._evidence[cell] -= 1
            if self._evidence[cell] <= 0:
                del self._evidence[cell]
                if cell in self.blocked:
                    self.blocked.discard(cell)
                    changed = True
        return changed

    def sees_through(self, pose: Pose, scan: RangeScan, cell: Cell) -> bool:
        """Whether the beam nearest to the cell's centre passes beyond the cell."""
        cx, cy = self.layout.centre(cell)
        dist = math.hypot(cx - pose.x, cy - pose.y)
        if dist < 0.3:
            return True  # we are standing in it
        bearing = math.atan2(cy - pose.y, cx - pose.x) - pose.theta
        step = 2 * math.pi / len(scan.angles)
        beam = round(bearing / step) % len(scan.angles)
        return bool(scan.ranges[beam] >= min(dist + 0.45, scan.max_range))
