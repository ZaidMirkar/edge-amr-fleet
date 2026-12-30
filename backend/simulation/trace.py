"""Records true robot motion for plots, CSV export and reproducibility checks."""

from __future__ import annotations

import csv
import hashlib
import struct
from pathlib import Path

from backend.simulation.world import World

COLUMNS = ("time", "robot", "x", "y", "theta", "v", "w", "soc", "payload", "failed")


Row = tuple[float, str, float, float, float, float, float, float, float, int]


class Trace:
    def __init__(self) -> None:
        self.rows: list[Row] = []
        self._hash = hashlib.sha256()

    def record(self, world: World) -> None:
        for r in world.robots.values():
            values = (*r.pose, r.v, r.w, r.soc, r.payload)
            self.rows.append((world.time, r.id, *values, int(r.failed)))
            self._hash.update(r.id.encode())
            self._hash.update(struct.pack("<8d?", world.time, *values, r.failed))

    @property
    def digest(self) -> str:
        """SHA-256 of every recorded float. Equal digests mean bit-identical runs."""
        return self._hash.hexdigest()

    def path_of(self, robot_id: str) -> list[tuple[float, float]]:
        return [(row[2], row[3]) for row in self.rows if row[1] == robot_id]

    def write_csv(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            writer.writerows(self.rows)
