"""The interface between an agent and a robot body.

An agent never knows which driver it has. Moving from simulation to hardware means writing one
class with these members. ``backend/hal/remote.py`` (simulated body) and the ROS 2 adapter are two
examples.
"""

from __future__ import annotations

from typing import Protocol

from backend.core.types import ActuatorCommand, Pose, SensorFrame


class RobotDriver(Protocol):
    @property
    def start(self) -> Pose | None:
        """Where the robot stands on the map, or None until that is known."""
        ...

    @property
    def conditions(self) -> tuple[float, frozenset[str]]:
        """Simulated radio faults: loss rate and unreachable robots. (0.0, frozenset()) on real
        robots."""
        ...

    @property
    def behind(self) -> bool:
        """Whether older sensor frames are still queued."""
        ...

    def wait(self, timeout: float) -> bool:
        """Block until a frame is ready. Returns False if none came in time."""
        ...

    def read(self) -> SensorFrame | None:
        """The next sensor frame, or None if nothing has arrived since the last call.

        Odometry is the motion since the previous frame. So deliver queued frames one by one, oldest
        first, or add up the odometry of those that are left out.
        """
        ...

    def write(self, command: ActuatorCommand) -> None:
        """Apply a command. The driver must stop the robot if commands stop arriving."""
        ...

    def emergency_stop(self) -> None:
        """Stop now and ignore commands until the driver is restarted."""
        ...
