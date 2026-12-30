"""Driver for a robot body that lives in another process, reached over UDP.

The simulator server is one such body. A motor-controller board could speak the same protocol.
"""

from __future__ import annotations

import select
import socket
from typing import Any

import msgpack
import numpy as np

from backend.core.types import (
    ActuatorCommand,
    Odometry,
    Pose,
    PoseFix,
    RangeScan,
    SensorFrame,
    VelocityCommand,
)


def pack_frame(frame: SensorFrame) -> bytes:
    fix, scan, odom = frame.pose_fix, frame.scan, frame.odometry
    data: bytes = msgpack.packb([
        frame.time, (odom.distance, odom.dtheta, odom.v, odom.w), frame.battery_soc,
        frame.payload, frame.item, frame.charging,
        None if fix is None else (tuple(fix.pose), fix.xy_std, fix.theta_std),
        None if scan is None else (scan.ranges.astype("<f4").tobytes(), scan.max_range),
    ])
    return data


def unpack_frame(data: bytes) -> SensorFrame:
    time, odom, soc, payload, item, charging, fix, scan = msgpack.unpackb(data, use_list=False)
    range_scan = None
    if scan is not None:
        sent = np.frombuffer(scan[0], dtype="<f4")
        # 4-byte numbers are rounded. A beam that hit nothing must still be exactly max_range.
        ranges = np.where(sent >= np.float32(scan[1]), scan[1], sent.astype(np.float64))
        angles = np.arange(len(ranges)) * (2 * np.pi / len(ranges))
        range_scan = RangeScan(angles, ranges, scan[1])
    pose_fix = None if fix is None else PoseFix(Pose(*fix[0]), fix[1], fix[2])
    return SensorFrame(time, Odometry(*odom), soc, payload, item, charging, pose_fix, range_scan)


def pack_command(robot_id: str, command: ActuatorCommand, stop: bool = False) -> bytes:
    velocity = command.velocity
    data: bytes = msgpack.packb(
        [robot_id, velocity.v, velocity.w, command.action, command.item, stop]
    )
    return data


def unpack_command(data: bytes) -> tuple[str, ActuatorCommand, bool]:
    robot_id, v, w, action, item, stop = msgpack.unpackb(data)
    return str(robot_id), ActuatorCommand(VelocityCommand(float(v), float(w)), action, item), stop


class RemoteDriver:
    """Implements ``RobotDriver``. ``conditions`` carries simulated radio conditions, if any."""

    def __init__(self, robot_id: str, server: tuple[str, int]) -> None:
        self.robot_id = robot_id
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.connect(server)
        self._sock.setblocking(False)
        self.start: Pose | None = None
        self.conditions: tuple[float, frozenset[str]] = (0.0, frozenset())
        self.write_hello()

    def write_hello(self) -> None:
        """Tell the body where we are. A zero command is always safe."""
        self._send(pack_command(self.robot_id, ActuatorCommand()))

    def _send(self, data: bytes) -> None:
        try:
            self._sock.send(data)
        except OSError:
            pass  # the server is restarting; its watchdog keeps the robot stopped

    def wait(self, timeout: float) -> bool:
        """Block until a frame may be available."""
        return bool(select.select([self._sock], [], [], timeout)[0])

    @property
    def behind(self) -> bool:
        """More frames are already waiting, so we are not up to date."""
        return self.wait(0.0)

    def read(self) -> SensorFrame | None:
        """Oldest unread frame. None may be skipped, because odometry is a difference."""
        try:
            message: Any = msgpack.unpackb(self._sock.recv(65535), use_list=False)
        except OSError:
            return None
        start, loss, cut, frame = message
        self.start = Pose(*start)
        self.conditions = (loss, frozenset(cut))
        if frame is None:
            return None  # the simulation is paused; this only shows that it is still there
        return unpack_frame(frame)

    def write(self, command: ActuatorCommand) -> None:
        self._send(pack_command(self.robot_id, command))

    def emergency_stop(self) -> None:
        """Stop the simulated body. It would obey a later command, so call this last."""
        self._send(pack_command(self.robot_id, ActuatorCommand(), stop=True))
