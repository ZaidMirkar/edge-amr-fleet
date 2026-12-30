# ROS 2 workspace

> **Not verified with real ROS 2 or a robot.** The conversions and the node's logic are tested against stand-in modules
> (`tests/test_ros_convert.py`).

Package `edge_amr` lets the fleet agent drive a robot that speaks ROS 2.

| File | Content |
|---|---|
| `src/edge_amr/edge_amr/agent_node.py` | The node: sensors in, wheel speeds out, stops if odometry or lidar falls silent |
| `src/edge_amr/edge_amr/convert.py` | Conversions between ROS messages and the agent's types |
| `src/edge_amr/config/fleet.yaml` | Example with three robots and their addresses |
| `src/edge_amr/launch/agent.launch.py` | `ros2 launch edge_amr agent.launch.py robot:=R01` |

## How to run

What works without ROS 2, in the project's main folder with the environment active:

```bash
python -m pytest tests/test_ros_convert.py
```

On a robot with ROS 2 Jazzy (**not tried yet**):

```bash
cd ros2_ws && colcon build && source install/setup.bash
ros2 launch edge_amr agent.launch.py robot:=R01
```

Steps, wiring and safety checks: [hardware deployment](../documentation/hardware-deployment.md).
