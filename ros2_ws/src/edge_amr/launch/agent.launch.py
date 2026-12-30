"""ros2 launch edge_amr agent.launch.py robot:=R01"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description() -> LaunchDescription:
    robot = LaunchConfiguration("robot")
    settings = PathJoinSubstitution([FindPackageShare("edge_amr"), "config", "fleet.yaml"])
    return LaunchDescription([
        DeclareLaunchArgument("robot", default_value="R01"),
        Node(package="edge_amr", executable="agent", namespace=robot, name="fleet_agent",
             parameters=[settings, {"robot_id": robot}], output="screen"),
    ])
