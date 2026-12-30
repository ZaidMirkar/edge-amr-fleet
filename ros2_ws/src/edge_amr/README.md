# ROS 2 Package `edge_amr`

> **Not verified with real ROS 2 or a robot.**

A thin adapter. It translates ROS 2 messages into a sensor frame, calls the same `RobotAgent` as in the simulation, and turns its answer into wheel
speeds. The agent does not know that ROS exists.

| File | Purpose |
|---|---|
| `edge_amr/agent_node.py` | The node. Stops the wheels when odometry falls silent |
| `edge_amr/convert.py` | Conversions. Plain functions, so they can be tested without ROS |
| `config/fleet.yaml` | Names and addresses of the robots |
| `launch/agent.launch.py` | Starts the node for one robot |
| `package.xml`, `setup.py`, `setup.cfg`, `resource/` | Required by the ROS 2 build system |

Build and bring-up: [hardware deployment](../../../documentation/hardware-deployment.md).
