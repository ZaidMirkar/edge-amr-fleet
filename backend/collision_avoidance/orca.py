"""Optimal Reciprocal Collision Avoidance (van den Berg et al., 2011).

Each pair of robots shares the effort of avoiding each other equally. For each neighbour, ORCA
derives one half-plane of permitted velocities. The robot then takes the permitted velocity closest
to the one it wants, found by a small linear program.

ORCA suits open floors. It assumes robots can move in any direction at once and it has no notion of
narrow aisles, where two robots meeting head-on simply stop. The fleet therefore uses cell claims,
and ORCA is evaluated separately in experiments/orca_study.py.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Vec = tuple[float, float]
EPS = 1e-9


@dataclass(frozen=True)
class Neighbour:
    position: Vec
    velocity: Vec
    radius: float


@dataclass(frozen=True)
class Line:
    """Permitted velocities lie to the left of ``direction`` through ``point``."""

    point: Vec
    direction: Vec


def _det(a: Vec, b: Vec) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _orca_line(
    position: Vec, velocity: Vec, radius: float, other: Neighbour, tau: float, dt: float
) -> Line:
    rel_p = (other.position[0] - position[0], other.position[1] - position[1])
    rel_v = (velocity[0] - other.velocity[0], velocity[1] - other.velocity[1])
    dist2, r = _dot(rel_p, rel_p), radius + other.radius
    # When already overlapping, resolve within one time step instead of the horizon.
    inv = 1.0 / (tau if dist2 > r * r else dt)
    w = (rel_v[0] - inv * rel_p[0], rel_v[1] - inv * rel_p[1])
    w2, along = _dot(w, w), _dot(w, rel_p)
    if dist2 <= r * r or (along < 0 and along * along > r * r * w2):
        length = math.sqrt(w2)  # closest point is on the rounded end of the velocity obstacle
        unit = (w[0] / length, w[1] / length) if length > EPS else (1.0, 0.0)
        direction = (unit[1], -unit[0])
        push = r * inv - length
        u = (push * unit[0], push * unit[1])
    else:
        leg = math.sqrt(dist2 - r * r)  # closest point is on one of the straight sides
        if _det(rel_p, w) > 0:
            direction = ((rel_p[0] * leg - rel_p[1] * r) / dist2,
                         (rel_p[0] * r + rel_p[1] * leg) / dist2)
        else:
            direction = (-(rel_p[0] * leg + rel_p[1] * r) / dist2,
                         -(-rel_p[0] * r + rel_p[1] * leg) / dist2)
        amount = _dot(rel_v, direction)
        u = (amount * direction[0] - rel_v[0], amount * direction[1] - rel_v[1])
    return Line((velocity[0] + 0.5 * u[0], velocity[1] + 0.5 * u[1]), direction)


def _on_line(
    lines: Sequence[Line], i: int, limit: float, target: Vec, by_direction: bool
) -> Vec | None:
    """Best velocity on line i that satisfies lines 0..i-1 and the speed limit."""
    line = lines[i]
    along = _dot(line.point, line.direction)
    root = along * along + limit * limit - _dot(line.point, line.point)
    if root < 0:
        return None
    half = math.sqrt(root)
    low, high = -along - half, -along + half
    for other in lines[:i]:
        denominator = _det(line.direction, other.direction)
        numerator = _det(other.direction, (line.point[0] - other.point[0],
                                           line.point[1] - other.point[1]))
        if abs(denominator) <= EPS:
            if numerator < 0:
                return None
            continue
        t = numerator / denominator
        if denominator >= 0:
            high = min(high, t)
        else:
            low = max(low, t)
        if low > high:
            return None
    if by_direction:
        t = high if _dot(target, line.direction) > 0 else low
    else:
        wanted = _dot(line.direction, (target[0] - line.point[0], target[1] - line.point[1]))
        t = max(low, min(high, wanted))
    return line.point[0] + t * line.direction[0], line.point[1] + t * line.direction[1]


def _violation(line: Line, v: Vec) -> float:
    return _det(line.direction, (line.point[0] - v[0], line.point[1] - v[1]))


def _solve(
    lines: Sequence[Line], limit: float, target: Vec, by_direction: bool = False
) -> tuple[int, Vec]:
    """Incremental 2D linear program. Returns the first unsatisfiable line, or len(lines)."""
    if by_direction:
        result = (target[0] * limit, target[1] * limit)
    else:
        speed = math.hypot(*target)
        scale = limit / speed if speed > limit else 1.0
        result = (target[0] * scale, target[1] * scale)
    for i, line in enumerate(lines):
        if _violation(line, result) > 0:
            new = _on_line(lines, i, limit, target, by_direction)
            if new is None:
                return i, result
            result = new
    return len(lines), result


def _least_bad(lines: Sequence[Line], start: int, limit: float, result: Vec) -> Vec:
    """When no velocity satisfies every line, minimize the largest violation."""
    distance = 0.0
    for i in range(start, len(lines)):
        if _violation(lines[i], result) <= distance:
            continue
        projected = []
        for other in lines[:i]:
            determinant = _det(lines[i].direction, other.direction)
            if abs(determinant) <= EPS:
                if _dot(lines[i].direction, other.direction) > 0:
                    continue
                point = ((lines[i].point[0] + other.point[0]) / 2,
                         (lines[i].point[1] + other.point[1]) / 2)
            else:
                t = _det(other.direction, (lines[i].point[0] - other.point[0],
                                           lines[i].point[1] - other.point[1])) / determinant
                point = (lines[i].point[0] + t * lines[i].direction[0],
                         lines[i].point[1] + t * lines[i].direction[1])
            d = (other.direction[0] - lines[i].direction[0],
                 other.direction[1] - lines[i].direction[1])
            length = math.hypot(*d) or 1.0
            projected.append(Line(point, (d[0] / length, d[1] / length)))
        goal = (-lines[i].direction[1], lines[i].direction[0])
        failed, new = _solve(projected, limit, goal, by_direction=True)
        if failed == len(projected):
            result = new
        distance = _violation(lines[i], result)
    return result


def orca_velocity(
    position: Vec, velocity: Vec, preferred: Vec, radius: float, max_speed: float,
    neighbours: Sequence[Neighbour], tau: float = 3.0, dt: float = 0.05,
) -> Vec:
    """New velocity that avoids collisions for ``tau`` seconds if the neighbours do likewise."""
    lines = [_orca_line(position, velocity, radius, n, tau, dt) for n in neighbours]
    failed, result = _solve(lines, max_speed, preferred)
    if failed < len(lines):
        result = _least_bad(lines, failed, max_speed, result)
    return result
