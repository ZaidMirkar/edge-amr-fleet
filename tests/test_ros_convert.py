"""The ROS adapter: conversions, and our node against stand-in modules. ROS itself is not tested."""

import math
import signal
import sys
import time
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


def test_an_object_too_close_to_measure_is_not_free_space():
    ranges = np.full(360, 5.0)
    ranges[0], ranges[90] = -np.inf, np.inf  # too close, and nothing in range (REP 117)
    scan = range_scan(Msg(ranges=ranges, range_min=0.1, range_max=8.0, angle_min=0.0,
                          angle_increment=math.radians(1)), 360)
    assert scan.ranges[0] == 0.1 and scan.ranges[90] == 8.0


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

    def destroy_node(self):
        pass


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
        "rclpy.signals": {"SignalHandlerOptions": Msg(NO="no handlers", ALL="all")},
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


CONFIG = str(Path(__file__).parents[1] / "configs/default.yaml")


@pytest.fixture
def node(ros, monkeypatch):
    monkeypatch.setattr(FakeRosNode, "given", {"listen": "127.0.0.1:0", "config": CONFIG})
    node = ros.FleetAgent()
    yield node
    node.transport.close()


def see(node, *topics, x=3.5):
    """One round of messages from a robot that stands in the south-west corner."""
    pose = odometry(x, 1.5, 0.0).pose.pose
    messages = {
        "pose": Msg(pose=Msg(pose=pose, covariance=[1e-4] * 36)), "battery": Msg(percentage=0.8),
        "odom": odometry(x, 1.5, 0.0),
        "scan": Msg(ranges=np.full(360, 5.0), range_min=0.1, range_max=6.0, angle_min=0.0,
                    angle_increment=math.radians(1)),
    }
    for topic in topics:
        node.inputs[topic](messages[topic])


@pytest.mark.parametrize("silent", ["odom", "scan"])
def test_node_drives_only_while_its_sensors_are_alive(node, silent):
    node.tick()
    assert node.sent["cmd_vel"] == []            # nothing known yet, so no command
    see(node, "pose", "battery")
    for _ in range(5):
        node.now += node.period
        see(node, "odom", "scan")
        node.tick()
    assert len(node.sent["cmd_vel"]) == 5
    node.now += 0.6
    see(node, *{"odom", "scan"} - {silent})      # one sensor falls silent, the other goes on
    node.tick()
    last = node.sent["cmd_vel"][-1]
    assert (len(node.sent["cmd_vel"]), last.linear.x, last.angular.z) == (6, 0.0, 0.0)
    assert node.driver.read() is None


def test_node_does_not_drive_before_the_first_scan(node):
    see(node, "pose", "battery", "odom")
    node.tick()
    assert node.sent["cmd_vel"] == [] and node.agent.agent is None


def test_motion_before_the_first_absolute_pose_is_not_counted_twice(node):
    for x in (0.0, 1.0, 2.0):                    # pushed by hand to its starting place
        see(node, "odom", x=x)
    see(node, "pose", "battery", "scan", x=2.0)
    see(node, "odom", x=2.1)
    frame = node.driver.read()
    assert node.driver.start.x == 2.0 and frame.odometry.distance == pytest.approx(0.1)


@pytest.mark.parametrize("request_to_end", [signal.SIGINT, signal.SIGTERM])
def test_node_stops_the_wheels_when_it_is_ended(ros, monkeypatch, request_to_end):
    """rclpy's own signal handlers close the publishers first, so they must be off."""
    monkeypatch.setattr(FakeRosNode, "given", {"listen": "127.0.0.1:0", "config": CONFIG})
    options, nodes = {}, []

    def spin(node):
        nodes.append(node)
        signal.raise_signal(request_to_end)
        time.sleep(1)

    ros.rclpy.init = lambda **given: options.update(given)
    ros.rclpy.spin, ros.rclpy.try_shutdown = spin, lambda: None
    old = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        ros.main()
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)
    assert options == {"signal_handler_options": "no handlers"}
    assert [t.linear.x for t in nodes[0].sent["cmd_vel"]] == [0.0]
