"""Noisy sensors for one robot.

This file is the only path from ground truth to an agent. Each sensor draws from its own random
stream, so changing how often one is read does not disturb the others.
"""

from __future__ import annotations

import math

import numpy as np

from backend.core.config import SensorConfig
from backend.core.geometry import wrap_angle
from backend.core.rng import stream
from backend.core.types import FloatArray, Odometry, Pose, PoseFix, RangeScan
from backend.environment.layout import WarehouseLayout


class SensorSuite:
    def __init__(self, cfg: SensorConfig, seed: int, robot_id: str) -> None:
        self.cfg = cfg
        self._odom_rng = stream(seed, robot_id, "odometry")
        self._marker_rng = stream(seed, robot_id, "marker")
        self._scan_rng = stream(seed, robot_id, "scan")
        self._battery_rng = stream(seed, robot_id, "battery")
        self._scale = 1.0 + cfg.odom_scale_bias * float(self._odom_rng.standard_normal())
        self._distance = 0.0
        self._abs_distance = 0.0
        self._turn = 0.0
        self._abs_turn = 0.0
        self._on_marker = False
        self.beam_angles: FloatArray = np.arange(cfg.scan_beams) * (2 * math.pi / cfg.scan_beams)

    def accumulate(self, distance: float, turn: float) -> None:
        """Add the true wheel motion of one physics step."""
        self._distance += distance
        self._abs_distance += abs(distance)
        self._turn += turn
        self._abs_turn += abs(turn)

    def odometry(self, v: float, w: float) -> Odometry:
        """Motion since the last call. Error variance grows with distance and angle covered."""
        cfg = self.cfg
        n_dist, n_turn, n_drift = self._odom_rng.standard_normal(3)
        root_d, root_t = math.sqrt(self._abs_distance), math.sqrt(self._abs_turn)
        distance = self._distance * self._scale + cfg.odom_distance_noise * root_d * n_dist
        turn = (
            self._turn
            + cfg.odom_heading_noise * root_t * n_turn
            + cfg.odom_drift_noise * root_d * n_drift
        )
        self._distance = self._abs_distance = self._turn = self._abs_turn = 0.0
        return Odometry(float(distance), float(turn), v * self._scale, w)

    def marker(self, pose: Pose, layout: WarehouseLayout) -> PoseFix | None:
        """Pose fix on arriving at a floor marker: at most one per visit, sometimes missed."""
        cell = layout.cell_at(pose.x, pose.y)
        cx, cy = layout.centre(cell)
        near = math.hypot(pose.x - cx, pose.y - cy) <= self.cfg.marker_radius
        on_marker = near and layout.has_marker(cell)
        arrived = on_marker and not self._on_marker
        self._on_marker = on_marker
        if not arrived:
            return None
        cfg = self.cfg
        missed = self._marker_rng.random() < cfg.marker_dropout
        nx, ny, nt = self._marker_rng.standard_normal(3)
        if missed:
            return None
        measured = Pose(
            float(pose.x + cfg.marker_xy_noise * nx),
            float(pose.y + cfg.marker_xy_noise * ny),
            wrap_angle(float(pose.theta + cfg.marker_heading_noise * nt)),
        )
        return PoseFix(measured, cfg.marker_xy_noise, cfg.marker_heading_noise)

    def scan(self, true_ranges: FloatArray) -> RangeScan:
        """Add noise to beams that hit something. Beams that hit nothing stay at max range."""
        cfg = self.cfg
        noise = cfg.scan_noise * self._scan_rng.standard_normal(len(true_ranges))
        hit = true_ranges < cfg.scan_range
        ranges = np.where(hit, np.clip(true_ranges + noise, 0.0, cfg.scan_range), cfg.scan_range)
        return RangeScan(self.beam_angles, ranges, cfg.scan_range)

    def battery(self, soc: float) -> float:
        noisy = soc + self.cfg.battery_noise * float(self._battery_rng.standard_normal())
        return max(0.0, min(1.0, noisy))
