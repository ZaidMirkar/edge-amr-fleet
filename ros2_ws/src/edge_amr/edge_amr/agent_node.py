"""ROS 2 node that lets the fleet agent drive a robot.

STATUS: written against the documented rclpy interface but NEVER RUN. No ROS 2 installation and no
robot were available. Test it with the wheels off the ground first.

In:  odom (nav_msgs/Odometry), scan (sensor_msgs/LaserScan), battery (sensor_msgs/BatteryState),
     pose (geometry_msgs/PoseWithCovarianceStamped), load (std_msgs/String, empty = no load),
     docked (std_msgs/Bool)
Out: cmd_vel (geometry_msgs/Twist), action (std_msgs/String: "pick T001", "drop" or "charge")

Robots still talk to each other over the project's own UDP protocol. ROS topics stay on the robot.
"""

from __future__ import annotations

import json
import signal
from pathlib import Path

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from nav_msgs.msg import Odometry as OdometryMsg
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import BatteryState, LaserScan
from std_msgs.msg import Bool, String

from backend.agents.node import AgentNode
from backend.communication.udp import UdpTransport, parse_address
from backend.core.config import load_config
from backend.core.types import ActuatorCommand, Odometry, Pose, PoseFix, RangeScan, SensorFrame
from edge_amr.convert import OdometryDelta, pose_fix, range_scan


class RosDriver:
    """The robot body as seen through ROS topics. Same methods as the simulator's driver."""

    def __init__(self, node: Node, beams: int, silence: float = 0.5) -> None:
        self.node, self.beams, self.silence = node, beams, silence
        self.start: Pose | None = None      # set by the first absolute pose
        self.conditions: tuple[float, frozenset[str]] = (0.0, frozenset())  # nothing is simulated
        self.behind = False
        self._delta = OdometryDelta()
        self._odometry: Odometry | None = None
        self._moved = [0.0, 0.0]            # motion not yet given to the agent
        self._scan: RangeScan | None = None
        self._fix: PoseFix | None = None
        self._battery: float | None = None
        self._load: str | None = None
        self._docked = False
        self._last_odometry = self._last_scan = -1.0  # clock times; -1.0 = never
        self._begin = self._clock()
        sensor = qos_profile_sensor_data
        node.create_subscription(OdometryMsg, "odom", self._on_odometry, sensor)
        node.create_subscription(LaserScan, "scan", self._on_scan, sensor)
        node.create_subscription(BatteryState, "battery", self._on_battery, sensor)
        node.create_subscription(PoseWithCovarianceStamped, "pose", self._on_pose, 5)
        node.create_subscription(String, "load", self._on_load, 5)
        node.create_subscription(Bool, "docked", self._on_docked, 5)
        self._wheels = node.create_publisher(Twist, "cmd_vel", 5)
        self._actions = node.create_publisher(String, "action", 5)

    def _clock(self) -> float:
        return self.node.get_clock().now().nanoseconds * 1e-9

    def _on_odometry(self, message: OdometryMsg) -> None:
        step = self._delta.update(message)
        self._moved[0] += step.distance
        self._moved[1] += step.dtheta
        self._odometry, self._last_odometry = step, self._clock()

    def _on_scan(self, message: LaserScan) -> None:
        self._scan, self._last_scan = range_scan(message, self.beams), self._clock()

    def _on_battery(self, message: BatteryState) -> None:
        if 0.0 <= message.percentage <= 1.0:  # NaN if the driver does not know it
            self._battery = float(message.percentage)

    def _on_pose(self, message: PoseWithCovarianceStamped) -> None:
        self._fix = pose_fix(message)
        if self.start is None:
            self.start = self._fix.pose
            self._moved = [0.0, 0.0]  # what happened before is already part of this pose

    def _on_load(self, message: String) -> None:
        self._load = message.data or None

    def _on_docked(self, message: Bool) -> None:
        self._docked = message.data

    @property
    def blind(self) -> bool:
        """Wheel sensors or lidar are silent. Without the lidar the safety shield sees nothing."""
        return self._clock() - min(self._last_odometry, self._last_scan) > self.silence

    # -- used by AgentNode ---------------------------------------------------------------------

    def wait(self, timeout: float) -> bool:
        return True  # called from a timer

    def read(self) -> SensorFrame | None:
        """Everything since the last call, or None while an essential sensor is silent. The agent
        then gives no command, and ``FleetAgent.tick`` stops the wheels."""
        now = self._clock()
        if self._odometry is None or self.start is None or self._battery is None or self.blind:
            return None
        odometry = Odometry(self._moved[0], self._moved[1], self._odometry.v, self._odometry.w)
        frame = SensorFrame(
            now - self._begin, odometry, self._battery, 0.0, self._load, self._docked,
            self._fix, self._scan,
        )
        self._moved, self._fix, self._scan = [0.0, 0.0], None, None
        return frame

    def write(self, command: ActuatorCommand) -> None:
        twist = Twist()
        twist.linear.x, twist.angular.z = float(command.velocity.v), float(command.velocity.w)
        self._wheels.publish(twist)
        if command.action is not None:
            self._actions.publish(String(data=f"{command.action} {command.item or ''}".strip()))

    def emergency_stop(self) -> None:
        self._wheels.publish(Twist())


class FleetAgent(Node):
    def __init__(self) -> None:
        super().__init__("fleet_agent")
        text = {name: self.declare_parameter(name, default).value for name, default in (
            ("robot_id", "R01"), ("listen", "0.0.0.0:9101"), ("config", "configs/default.yaml"),
            ("overrides", "{}"), ("key_file", ""),
        )}
        peers = self.declare_parameter("peers", [""]).value
        cfg = load_config(Path(text["config"]), json.loads(text["overrides"]))
        addresses = {n: parse_address(a) for n, a in (p.split("=", 1) for p in peers if p)}
        key = Path(text["key_file"]).read_bytes().strip() if text["key_file"] else None
        self.driver = RosDriver(self, cfg.sensors.scan_beams)
        self.transport = UdpTransport(parse_address(text["listen"]), addresses)
        self.agent = AgentNode(text["robot_id"], cfg, self.transport, self.driver, key)
        self.create_timer(1.0 / cfg.simulation.control_hz, self.tick)

    def tick(self) -> None:
        if self.agent.agent is not None and self.driver.blind:
            self.driver.emergency_stop()  # do not keep the last command
            return
        self.agent.spin_once()


def main() -> None:
    # The handlers of rclpy close all publishers on Ctrl+C, so the stop below could not be sent.
    # Without them Python raises KeyboardInterrupt, here also when the program is asked to end.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    node = FleetAgent()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.driver.emergency_stop()
        node.transport.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
