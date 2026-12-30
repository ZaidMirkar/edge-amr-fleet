"""Extended Kalman filter for the robot's own pose.

State: x, y, theta. Odometry predicts. Floor markers and lidar ranges to known walls correct.
"""

from __future__ import annotations

import math

import numpy as np

from backend.core.config import SensorConfig
from backend.core.geometry import raycast_faces, wrap_angle
from backend.core.types import FloatArray, Odometry, Pose, PoseFix, RangeScan
from backend.environment.layout import WarehouseLayout

GATE = 16.27  # 99.9 % point of the chi-squared distribution with 3 degrees of freedom
MAX_REJECTS = 3
RANGE_GATE = 0.25    # metres of disagreement after which a beam is assumed to hit something else
RANGE_STD = 0.06     # above the sensor's own noise, because neighbouring beams err together
MIN_BEAMS = 10
MIN_INCIDENCE = 0.3  # ignore beams grazing a wall, where a small error moves the range a lot


class Localizer:
    def __init__(self, pose: Pose, cfg: SensorConfig, start_std: float = 0.02) -> None:
        self.cfg = cfg
        self.pose = pose
        self.cov: FloatArray = np.eye(3) * start_std**2
        self._rejects = 0
        self._moved = True

    @property
    def xy_std(self) -> float:
        """Standard deviation along the worst direction in the plane."""
        return float(math.sqrt(np.linalg.eigvalsh(self.cov[:2, :2])[-1]))

    def predict(self, odom: Odometry) -> None:
        cfg = self.cfg
        d, turn = odom.distance, odom.dtheta
        if d == 0.0 and turn == 0.0:
            return
        self._moved = True
        mid = self.pose.theta + turn / 2
        c, s = math.cos(mid), math.sin(mid)
        self.pose = Pose(
            self.pose.x + d * c, self.pose.y + d * s, wrap_angle(self.pose.theta + turn)
        )
        jac = np.array([[1, 0, -d * s], [0, 1, d * c], [0, 0, 1]])
        along = np.array([[c], [s], [0.0]])
        # The fixed scale error is unknown to the robot, so it is treated as extra noise.
        var_d = cfg.odom_distance_noise**2 * abs(d) + (cfg.odom_scale_bias * d) ** 2
        var_t = cfg.odom_heading_noise**2 * abs(turn) + cfg.odom_drift_noise**2 * abs(d)
        self.cov = jac @ self.cov @ jac.T + var_d * (along @ along.T)
        self.cov[2, 2] += var_t

    def correct(self, fix: PoseFix) -> bool:
        """Fuse a marker reading. Returns False if it was rejected as an outlier.

        After several rejections in a row the filter itself is probably wrong, so it restarts from
        the marker.
        """
        noise = np.diag([fix.xy_std**2, fix.xy_std**2, fix.theta_std**2])
        innovation = np.array([
            fix.pose.x - self.pose.x,
            fix.pose.y - self.pose.y,
            wrap_angle(fix.pose.theta - self.pose.theta),
        ])
        spread = self.cov + noise
        weight = np.linalg.inv(spread)
        if innovation @ weight @ innovation > GATE:
            self._rejects += 1
            if self._rejects < MAX_REJECTS:
                return False
            self.pose, self.cov = fix.pose, noise
            self._rejects = 0
            return True
        self._rejects = 0
        gain = self.cov @ weight
        dx, dy, dt = gain @ innovation
        self.pose = Pose(
            float(self.pose.x + dx),
            float(self.pose.y + dy),
            wrap_angle(float(self.pose.theta + dt)),
        )
        self.cov = (np.eye(3) - gain) @ self.cov
        self.cov = (self.cov + self.cov.T) / 2
        return True

    def match_scan(self, scan: RangeScan, layout: WarehouseLayout) -> int:
        """Correct the pose by comparing measured ranges with the floor plan.

        For a wall facing along x at distance h, h = (X - x) / cos(phi), where phi is the beam's
        world angle. Differentiating gives one row of the measurement matrix per beam:
        [-1/cos(phi), 0, h tan(phi)]. A wall facing along y gives [0, -1/sin(phi), -h/tan(phi)].
        Beams that disagree by more than the gate are assumed to hit something that is not on the
        plan. Returns the number of beams used. Skipped while standing still, because repeating
        nearly the same measurement would make the filter overconfident.
        """
        if not self._moved:
            return 0
        self._moved = False
        phi = scan.angles + self.pose.theta
        cos, sin = np.cos(phi), np.sin(phi)
        origins = np.tile([self.pose.x, self.pose.y], (len(phi), 1))
        expected, face = raycast_faces(
            origins, np.column_stack((cos, sin)), layout.blocked, layout.cell_size, scan.max_range
        )
        toward = np.where(face == 0, cos, sin)
        residual = scan.ranges - expected
        good = (
            (face >= 0)
            & (scan.ranges < scan.max_range)
            & (np.abs(residual) < RANGE_GATE)
            & (np.abs(toward) > MIN_INCIDENCE)
        )
        used = int(good.sum())
        if used < MIN_BEAMS:
            return 0
        facing_x, toward, h = face[good] == 0, toward[good], expected[good]
        across = np.where(facing_x, sin[good], -cos[good])
        rows = np.column_stack((
            np.where(facing_x, -1 / toward, 0.0),
            np.where(facing_x, 0.0, -1 / toward),
            h * across / toward,
        ))
        information = np.linalg.inv(self.cov) + rows.T @ rows / RANGE_STD**2
        self.cov = np.linalg.inv(information)
        self.cov = (self.cov + self.cov.T) / 2
        dx, dy, dt = self.cov @ (rows.T @ residual[good]) / RANGE_STD**2
        self.pose = Pose(
            float(self.pose.x + dx),
            float(self.pose.y + dy),
            wrap_angle(float(self.pose.theta + dt)),
        )
        return used
