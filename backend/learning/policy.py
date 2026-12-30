"""A small policy, shared by all robots, that adjusts priorities and route choice to the situation.

It sees only what the robot already knows. It cannot break safety: it changes the *rank* of a
claim and two planning weights. The claim protocol, the planner's validity checks and the shield
stay as they are. ``experiments/learn.py`` searches the weights. All zero means classical.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.core.config import LearningConfig


@dataclass(frozen=True, slots=True)
class Situation:
    queue: int       # robots that report waiting for us
    nearby: int      # robots within 4 m
    remaining: int   # cells left to the goal


def rank_bonus(cfg: LearningConfig, s: Situation) -> float:
    """Seconds added to our cost of giving way."""
    return (cfg.rank_queue * s.queue + cfg.rank_nearby * s.nearby
            + cfg.rank_remaining * s.remaining / 10)


def switch_factor(cfg: LearningConfig, s: Situation) -> float:
    """Multiplies the gain that a new route must bring before we take it."""
    return _bounded(cfg.switch_base + cfg.switch_nearby * s.nearby)


def crowding_factor(cfg: LearningConfig, s: Situation) -> float:
    """Multiplies how strongly crowded zones are avoided."""
    return _bounded(cfg.crowd_base + cfg.crowd_nearby * s.nearby)


def _bounded(x: float) -> float:
    return math.exp(max(-2.0, min(2.0, x)))
