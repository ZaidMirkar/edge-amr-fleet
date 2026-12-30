"""Geometry helpers. All functions are pure."""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray

from backend.core.types import BoolArray, FloatArray


def wrap_angle(angle: float) -> float:
    """Wrap to the range [-pi, pi)."""
    return (angle + math.pi) % (2 * math.pi) - math.pi


def approach(current: float, target: float, max_step: float) -> float:
    """Move ``current`` towards ``target`` by at most ``max_step``."""
    return current + max(-max_step, min(max_step, target - current))


def disc_cell_clearance(x: float, y: float, radius: float, cx: int, cy: int, size: float) -> float:
    """Gap between a disc and a square cell. Negative when they overlap."""
    dx = x - min(max(x, cx * size), (cx + 1) * size)
    dy = y - min(max(y, cy * size), (cy + 1) * size)
    return math.hypot(dx, dy) - radius


def raycast_grid(
    origins: FloatArray, dirs: FloatArray, blocked: BoolArray, size: float, max_range: float
) -> FloatArray:
    """Distance from each origin to the first blocked cell along each unit direction."""
    return raycast_faces(origins, dirs, blocked, size, max_range)[0]


def raycast_faces(
    origins: FloatArray, dirs: FloatArray, blocked: BoolArray, size: float, max_range: float
) -> tuple[FloatArray, NDArray[np.int64]]:
    """Distances as in ``raycast_grid``, and which kind of face was hit.

    The face is 0 for a wall facing east or west, 1 for north or south, and -1 for no hit.

    ``origins`` and ``dirs`` have shape (n, 2); ``blocked`` is indexed [x, y]. Outside the grid
    counts as blocked. Uses the Amanatides-Woo grid walk, vectorized over rays: every iteration
    moves each unfinished ray across exactly one cell border, so no cell is skipped.
    """
    n = len(origins)
    pos = origins / size
    cell = np.floor(pos).astype(np.int64)
    step = np.where(dirs > 0, 1, -1)
    with np.errstate(divide="ignore", invalid="ignore"):
        delta = np.where(dirs != 0, 1.0 / np.abs(dirs), np.inf)
        border = np.where(dirs > 0, cell + 1 - pos, pos - cell)
        t_next = np.where(dirs != 0, border * delta, np.inf)
    limit = max_range / size
    result = np.full(n, limit)
    face = np.full(n, -1, dtype=np.int64)
    crossed = np.full(n, -1, dtype=np.int64)
    active = np.arange(n)
    travelled = np.zeros(n)
    width, height = blocked.shape
    while active.size:
        c = cell[active]
        outside = (c[:, 0] < 0) | (c[:, 1] < 0) | (c[:, 0] >= width) | (c[:, 1] >= height)
        hit = outside.copy()
        inside = ~outside
        hit[inside] = blocked[c[inside, 0], c[inside, 1]]
        result[active[hit]] = np.minimum(travelled[active[hit]], limit)
        face[active[hit]] = crossed[active[hit]]
        active = active[~hit]
        if not active.size:
            break
        axis = np.argmin(t_next[active], axis=1)
        crossed[active] = axis
        travelled[active] = t_next[active, axis]
        t_next[active, axis] += delta[active, axis]
        cell[active, axis] += step[active, axis]
        active = active[travelled[active] < limit]
    return result * size, face


def raycast_discs(
    origins: FloatArray, dirs: FloatArray, centres: FloatArray, radii: FloatArray
) -> FloatArray:
    """Distance from each origin to the nearest disc, or infinity. A ray inside a disc gives 0."""
    if len(centres) == 0:
        return np.full(len(origins), np.inf)
    rel = centres[None, :, :] - origins[:, None, :]
    along = np.einsum("nmk,nk->nm", rel, dirs)
    gap2 = np.einsum("nmk,nmk->nm", rel, rel) - radii[None, :] ** 2
    disc = along**2 - gap2
    hit = (disc >= 0) & (along > 0)
    dist = np.where(hit, along - np.sqrt(np.maximum(disc, 0.0)), np.inf)
    dist = np.where(gap2 <= 0, 0.0, dist)
    nearest: FloatArray = dist.min(axis=1)
    return nearest
