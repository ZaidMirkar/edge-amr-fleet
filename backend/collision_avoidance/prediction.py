"""Predicts whether two robots will come too close in the next few seconds.

This is probabilistic geometry, not a trained model.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from backend.core.types import FloatArray

INF = float("inf")


def time_to_collision(
    rel_pos: tuple[float, float], rel_vel: tuple[float, float], distance: float
) -> float:
    """Seconds until two discs touch at constant velocity, 0 if they already do, inf if never.

    Solves |p + v t| = R, a quadratic in t.
    """
    (px, py), (vx, vy) = rel_pos, rel_vel
    c = px * px + py * py - distance * distance
    if c <= 0:
        return 0.0
    a, b = vx * vx + vy * vy, px * vx + py * vy
    root = b * b - a * c
    if a == 0 or b >= 0 or root < 0:
        return INF
    return (-b - math.sqrt(root)) / a


def normal_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


@dataclass(frozen=True)
class Prediction:
    peer: str
    risk: float         # upper bound on the probability of contact at the worst moment
    time: float         # seconds until that moment
    x: float
    y: float
    ttc: float          # time to collision if both keep their current velocity


def positions(
    waypoints: Sequence[tuple[float, float, float]], times: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """Interpolate (time, x, y) waypoints. Before the first and after the last, stand still."""
    t = [w[0] for w in waypoints]
    return (
        np.interp(times, t, [w[1] for w in waypoints]),
        np.interp(times, t, [w[2] for w in waypoints]),
    )


def predict(
    peer: str, mine: Sequence[tuple[float, float, float]],
    theirs: Sequence[tuple[float, float, float]], velocity: tuple[float, float],
    peer_velocity: tuple[float, float], radius: float, std: float, growth: float,
    horizon: float = 5.0, step: float = 0.2,
) -> Prediction:
    """Compare two intended paths.

    Uncertainty grows with time: sigma(t) = std + growth * t. The probability uses the half-plane
    bound: contact needs the distance along the line between the robots to fall below 2R, whose
    chance is Phi((2R - d) / sigma). The disc lies inside that half-plane, so the bound is safe.
    """
    times = np.arange(0.0, horizon + step / 2, step)
    ax, ay = positions(mine, times)
    bx, by = positions(theirs, times)
    margin = (2 * radius - np.hypot(ax - bx, ay - by)) / (std + growth * times)
    worst = int(np.argmax(margin))
    rel = (bx[0] - ax[0], by[0] - ay[0])
    rel_v = (peer_velocity[0] - velocity[0], peer_velocity[1] - velocity[1])
    return Prediction(
        peer, normal_cdf(float(margin[worst])), float(times[worst]),
        float(ax[worst] + bx[worst]) / 2, float(ay[worst] + by[worst]) / 2,
        time_to_collision((float(rel[0]), float(rel[1])), rel_v, 2 * radius),
    )
