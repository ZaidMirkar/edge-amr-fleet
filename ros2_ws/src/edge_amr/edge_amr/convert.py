"""Conversions between ROS messages and the agent's own types.

Nothing here imports ROS. Functions only read message fields, so they are tested without ROS.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.core.geometry import wrap_angle
from backend.core.types import Odometry, Pose, PoseFix, RangeScan


def yaw(q: Any) -> float:
    """Heading of a quaternion, assuming the robot stands on a flat floor."""
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class OdometryDelta:
    """nav_msgs/Odometry holds an accumulated pose; the agent wants the change since last time."""

    def __init__(self) -> None:
        self._last: tuple[float, float, float] | None = None

    def update(self, message: Any) -> Odometry:
        p, twist = message.pose.pose, message.twist.twist
        x, y, theta = p.position.x, p.position.y, yaw(p.orientation)
        distance = dtheta = 0.0
        if self._last is not None:
            dx, dy = x - self._last[0], y - self._last[1]
            distance = math.hypot(dx, dy)
            dtheta = wrap_angle(theta - self._last[2])
            if dx * math.cos(theta) + dy * math.sin(theta) < 0:
                distance = -distance
        self._last = (x, y, theta)
        return Odometry(distance, dtheta, twist.linear.x, twist.angular.z)


def pose_fix(message: Any) -> PoseFix:
    """geometry_msgs/PoseWithCovarianceStamped, for example from AMCL or a floor marker reader."""
    p, cov = message.pose.pose, message.pose.covariance
    xy = math.sqrt(max(1e-6, (cov[0] + cov[7]) / 2))
    return PoseFix(Pose(p.position.x, p.position.y, yaw(p.orientation)), xy,
                   math.sqrt(max(1e-6, cov[35])))


def range_scan(message: Any, beams: int) -> RangeScan:
    """sensor_msgs/LaserScan reduced to ``beams`` evenly spaced directions, starting straight ahead
    and going counter-clockwise. Of several readings per direction the shortest is kept. A direction
    without any reading counts as free up to the maximum range. Minus infinity is ROS's sign for
    "too close to measure" (REP 117), so it counts as an obstacle at the minimum range."""
    ranges = np.asarray(message.ranges, dtype=float)
    limit = float(message.range_max)
    ranges = np.where(np.isneginf(ranges), message.range_min, ranges)
    ranges = np.where(np.isfinite(ranges) & (ranges >= message.range_min), ranges, limit)
    angles = message.angle_min + message.angle_increment * np.arange(len(ranges))
    slots = np.round(angles / (2 * np.pi / beams)).astype(int) % beams
    out = np.full(beams, limit)
    np.minimum.at(out, slots, np.minimum(ranges, limit))
    return RangeScan(np.arange(beams) * (2 * np.pi / beams), out, limit)
