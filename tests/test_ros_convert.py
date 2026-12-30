"""The ROS adapter's conversions. The ROS node itself could not be tested here."""

import math
import sys
from pathlib import Path
from types import SimpleNamespace as Msg

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "ros2_ws/src/edge_amr"))
from edge_amr.convert import OdometryDelta, pose_fix, range_scan, yaw  # noqa: E402


def quaternion(angle):
    return Msg(x=0.0, y=0.0, z=math.sin(angle / 2), w=math.cos(angle / 2))


def odometry(x, y, angle, v=0.0, w=0.0):
    pose = Msg(position=Msg(x=x, y=y), orientation=quaternion(angle))
    return Msg(pose=Msg(pose=pose), twist=Msg(twist=Msg(linear=Msg(x=v), angular=Msg(z=w))))


def test_yaw():
    for angle in (-3.0, -0.5, 0.0, 1.2, 3.1):
        assert yaw(quaternion(angle)) == pytest.approx(angle)


def test_odometry_becomes_relative_motion():
    delta = OdometryDelta()
    assert delta.update(odometry(5, 5, math.pi / 2)).distance == 0
    forward = delta.update(odometry(5, 5.1, math.pi / 2, v=1.0))
    assert (forward.distance, forward.v) == (pytest.approx(0.1), 1.0)
    assert delta.update(odometry(5, 5.05, math.pi / 2)).distance == pytest.approx(-0.05)
    delta.update(odometry(5, 5, 3.1))
    assert delta.update(odometry(5, 5, -3.1)).dtheta == pytest.approx(2 * math.pi - 6.2)


def test_pose_uncertainty():
    covariance = [0.0] * 36
    covariance[0] = covariance[7] = 0.04
    covariance[35] = 0.01
    pose = Msg(position=Msg(x=1.0, y=2.0), orientation=quaternion(0.3))
    fix = pose_fix(Msg(pose=Msg(pose=pose, covariance=covariance)))
    assert fix.pose == pytest.approx((1.0, 2.0, 0.3))
    assert (fix.xy_std, fix.theta_std) == (pytest.approx(0.2), pytest.approx(0.1))


def test_scan_starts_ahead_and_keeps_the_nearest_obstacle():
    ranges = np.full(360, 5.0)
    ranges[180] = 1.0              # straight ahead, since this scan starts at -180 degrees
    ranges[271] = 0.7              # about 91 degrees to the left
    ranges[10], ranges[11] = np.nan, 0.01  # no echo, and below the minimum range
    scan = range_scan(Msg(ranges=ranges, range_min=0.1, range_max=8.0, angle_min=-math.pi,
                          angle_increment=math.radians(1)), 72)
    assert scan.ranges[0] == 1.0 and scan.ranges[18] == 0.7
    assert scan.ranges.min() == 0.7 and len(scan.ranges) == 72


class FakeRosNode:
    """Stands in for rclpy.node.Node: records subscriptions and publishers, has a manual clock."""

    def __init__(self, name="x"):
        self.now, self.inputs, self.sent, self.params = 1.0, {}, {}, dict(type(self).given)

    given: dict = {}

    def get_clock(self):
        return Msg(now=lambda: Msg(nanoseconds=int(self.now * 1e9)))

    def create_subscription(self, kind, topic, callback, qos):
        self.inputs[topic] = callback

    def create_publisher(self, kind, topic, qos):
        self.sent[topic] = []
        return Msg(publish=self.sent[topic].append)

    def create_timer(self, period, callback):
        self.period = period

    def declare_parameter(self, name, default):
        return Msg(value=self.params.get(name, default))


@pytest.fixture
def ros(monkeypatch):
    """Replaces the ROS modules, so that our own node code runs. This does not test ROS."""
    from types import ModuleType

    class Twist:
        def __init__(self):
            self.linear, self.angular = Msg(x=0.0), Msg(z=0.0)

    names = {
        "rclpy": {}, "rclpy.node": {"Node": FakeRosNode},
        "rclpy.qos": {"qos_profile_sensor_data": 1},
        "geometry_msgs": {}, "geometry_msgs.msg": {"PoseWithCovarianceStamped": 0, "Twist": Twist},
        "nav_msgs": {}, "nav_msgs.msg": {"Odometry": 0},
        "sensor_msgs": {}, "sensor_msgs.msg": {"BatteryState": 0, "LaserScan": 0},
        "std_msgs": {}, "std_msgs.msg": {"Bool": 0, "String": Msg},
    }
    for name, content in names.items():
        module = ModuleType(name)
        module.__dict__.update(content)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, "edge_amr.agent_node", raising=False)
    import edge_amr.agent_node as agent_node
    return agent_node


def test_node_drives_only_while_its_sensors_are_alive(ros, monkeypatch):
    config = str(Path(__file__).parents[1] / "configs/default.yaml")
    monkeypatch.setattr(FakeRosNode, "given", {"listen": "127.0.0.1:0", "config": config})
    node = ros.FleetAgent()
    try:
        node.tick()
        assert node.sent["cmd_vel"] == []            # nothing known yet, so no command
        covariance = [1e-4] * 36
        pose = odometry(3.5, 1.5, 0.0).pose.pose
        node.inputs["pose"](Msg(pose=Msg(pose=pose, covariance=covariance)))
        node.inputs["battery"](Msg(percentage=0.8))
        for _ in range(5):
            node.now += node.period
            node.inputs["odom"](odometry(3.5, 1.5, 0.0))
            node.inputs["scan"](Msg(ranges=np.full(360, 5.0), range_min=0.1, range_max=6.0,
                                    angle_min=0.0, angle_increment=math.radians(1)))
            node.tick()
        assert len(node.sent["cmd_vel"]) == 5
        node.now += 0.6                              # odometry falls silent
        node.tick()
        last = node.sent["cmd_vel"][-1]
        assert (len(node.sent["cmd_vel"]), last.linear.x, last.angular.z) == (6, 0.0, 0.0)
    finally:
        node.transport.close()
