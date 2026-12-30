"""Starting point for a physical robot driver without ROS. NOT IMPLEMENTED, never run on hardware.

Every method raises, so it cannot be mistaken for a working driver.
"""

from __future__ import annotations

from backend.core.types import ActuatorCommand, Pose, SensorFrame


class HardwareDriver:
    """Fill in each method for your robot. See documentation/hardware-deployment.md."""

    start: Pose | None = None                                  # set it from the first floor marker
    conditions: tuple[float, frozenset[str]] = (0.0, frozenset())  # nothing is simulated
    behind = False

    def wait(self, timeout: float) -> bool:
        raise NotImplementedError("wait for the next control tick, 20 times a second")

    def read(self) -> SensorFrame | None:
        """Combine encoder and IMU motion since the last call, the newest lidar scan, any floor
        marker detection, the battery gauge and the load sensor."""
        raise NotImplementedError("connect encoders, IMU, lidar, marker camera and battery gauge")

    def write(self, command: ActuatorCommand) -> None:
        """Send v and w to the motor controller, and run a watchdog that stops the motors when no
        command arrives for about 0.2 s."""
        raise NotImplementedError("connect the motor controller")

    def emergency_stop(self) -> None:
        raise NotImplementedError("open the safety relay; do not rely on software alone")
