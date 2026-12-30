"""Plain data types shared by the world, the sensors and (later) the robot agents."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


class Cell(NamedTuple):
    """Grid cell. x grows east, y grows north, (0, 0) is the south-west corner."""

    x: int
    y: int


class Pose(NamedTuple):
    """Position in metres and heading in radians, anticlockwise from east."""

    x: float
    y: float
    theta: float


class OperatingState(Enum):
    """What a robot is doing. Communication health is tracked separately."""

    IDLE = "IDLE"
    MOVING = "MOVING"
    PICKING = "PICKING"
    DELIVERING = "DELIVERING"
    WAITING = "WAITING"
    REROUTING = "REROUTING"
    CHARGING = "CHARGING"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    COMMUNICATION_DEGRADED = "COMMUNICATION_DEGRADED"
    OFFLINE = "OFFLINE"


@dataclass(frozen=True, slots=True)
class VelocityCommand:
    """Requested forward speed (m/s) and turn rate (rad/s)."""

    v: float = 0.0
    w: float = 0.0


@dataclass(frozen=True, slots=True)
class ActuatorCommand:
    """Everything an agent can ask its robot to do in one control tick.

    ``action`` is "pick" (with ``item``), "drop", "charge" or None. Actions are requests: the result
    shows up in the next SensorFrame, so repeating one is harmless.
    """

    velocity: VelocityCommand = VelocityCommand()
    action: str | None = None
    item: str | None = None


@dataclass(frozen=True, slots=True)
class Odometry:
    """Noisy motion since the previous reading, plus measured velocities."""

    distance: float
    dtheta: float
    v: float
    w: float


@dataclass(frozen=True, slots=True)
class PoseFix:
    """Absolute pose measured from a floor marker."""

    pose: Pose
    xy_std: float
    theta_std: float


@dataclass(frozen=True, slots=True)
class RangeScan:
    """Lidar scan. ``angles`` are relative to the robot's heading.

    A beam that hits nothing reports ``max_range``.
    """

    angles: FloatArray
    ranges: FloatArray
    max_range: float


@dataclass(frozen=True, slots=True)
class SensorFrame:
    """Everything one robot can sense at one control tick.

    ``pose_fix`` and ``scan`` are None on ticks when that sensor has no new data.
    This type holds measurements only; ground truth must never be added to it.
    """

    time: float
    odometry: Odometry
    battery_soc: float
    payload: float
    item: str | None = None  # barcode of the load on board
    charging: bool = False
    pose_fix: PoseFix | None = None
    scan: RangeScan | None = None
