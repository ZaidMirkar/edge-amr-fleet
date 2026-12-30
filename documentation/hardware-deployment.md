# Hardware Deployment Guide

> **Status: not verified on hardware.** No robot, Raspberry Pi, Jetson, Docker or ROS 2 installation was available. The
> robot software was tested as separate processes on one Mac. The ROS 2 adapter was only run against stand-in modules.
> Commands below follow the tools' documentation but have not been executed on the target devices.

## 1. What runs where

| Computer | Program | Needed for driving? |
|---|---|---|
| On each robot | One agent | Yes |
| Any laptop | Dashboard | No, may be switched off at any time |
| Access point | Nothing of ours | Yes, for coordination. No internet needed |

## 2. Choosing the computer

| Device | System | Note |
|---|---|---|
| Raspberry Pi 5 or 4 (4 GB or more) | Ubuntu Server 24.04, 64-bit | ROS 2 Jazzy has [packages for this Ubuntu](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) |
| Jetson Orin Nano, JetPack 7.2 | Ubuntu 24.04 | An NVIDIA forum answer [recommends Jazzy here](https://forums.developer.nvidia.com/t/is-ros2-jazzy-the-correct-version-to-use-with-jetpack-7-2-1-ubuntu-24-04/382439) |
| Jetson Orin, JetPack 6 | Ubuntu 22.04 | Python is too old for this project (3.12 needed). Use a container |
| Original Jetson Nano | Ubuntu 18.04 | Container only. Not recommended |

The software needs no GPU.

## 3. What the robot must provide

| Need | Why |
|---|---|
| Differential drive that accepts forward and turning speed | Commands are sent 20 times a second |
| Wheel encoders and IMU | Position between markers |
| 2D lidar, all-round, 6 m or more, 10 Hz | Safety shield and position |
| Floor markers with a camera, or another absolute position source | Without one the robot cannot start |
| Battery gauge | Charging decisions |
| **Hardware emergency stop, independent of this software** | The software stop is not a safety function |

Measure your robot and set `robot`, `battery` and `sensors` in `configs/default.yaml`. Radius, braking and reaction time
matter most: the shield relies on them. All robots need **the same file**.

## 4. Network

1. Use one 5 GHz access point on its own local network. Turn off *client isolation*, or robots cannot reach each other.
2. Give every robot a fixed address, for example 192.168.10.11, .12 and .13. On Ubuntu, `/etc/netplan/60-robot.yaml`:

   ```yaml
   network:
     version: 2
     wifis:
       wlan0:
         addresses: [192.168.10.11/24]
         access-points:
           "your-network": {password: "your-password"}
   ```

   Then run `sudo netplan try`.
3. Turn off Wi-Fi power saving: `sudo iw dev wlan0 set power_save off`. It can delay packets.
4. Allow the port: `sudo ufw allow from 192.168.10.0/24 to any port 9101 proto udp`.

Clocks need not be synchronized. Traffic is reported in the results; it grows with the square of the fleet size, since
every robot sends one copy to every other.

**Security.** Without a key, anyone on the network can imitate a robot. Create one secret and copy it to all robots:

    head -c 32 /dev/urandom | base64 > fleet.key && chmod 600 fleet.key

Use it through `--key-file` (or `key_file` in ROS). It authenticates packets but does not encrypt them. **The dashboard does
not support a key yet**, so with a key it can neither see nor stop the robots. Use the hardware stop then.

## 5. Test the network before anything moves

```bash
ping -c 100 192.168.10.12           # expect no loss and a few ms
sudo apt install iperf3             # then: iperf3 -s on one robot, and on another:
iperf3 -u -b 5M -c 192.168.10.12
```

Drive a robot by hand to every corner and repeat. Robots are treated as silent after 1 s and lost after 3 s.

## 6. Install

**With ROS 2 (recommended).** On each robot, with Jazzy installed:

```bash
sudo apt install python3-numpy python3-yaml python3-msgpack python3-pip
sudo git clone <your copy of this project> /opt/edge-amr-fleet && cd /opt/edge-amr-fleet
sudo chown -R "$USER" .             # colcon writes into this folder
sudo pip install --break-system-packages --no-deps -e .
source /opt/ros/jazzy/setup.bash
cd ros2_ws && colcon build && source install/setup.bash
ros2 launch edge_amr agent.launch.py robot:=R01
```

Addresses are in `ros2_ws/src/edge_amr/config/fleet.yaml`. System packages are used on purpose, so that ROS and this
project share one NumPy. The robot code's tests pass with NumPy 1.26.4, PyYAML 6.0.1 and msgpack 1.0.3.

The topics are in the namespace of the robot, for example `/R01/odom`.

| Topic | Type | Direction |
|---|---|---|
| `odom` | nav_msgs/Odometry | in |
| `scan` | sensor_msgs/LaserScan | in |
| `battery` | sensor_msgs/BatteryState, `percentage` from 0 to 1 | in |
| `pose` | geometry_msgs/PoseWithCovarianceStamped, on the project's map | in |
| `load` | std_msgs/String, ID of the load on board or empty | in |
| `docked` | std_msgs/Bool, true while charging | in |
| `cmd_vel` | geometry_msgs/Twist | out |
| `action` | std_msgs/String: `pick T001`, `drop`, `charge` | out |

The lidar must sit at the robot's centre and face forward, because the adapter applies no mounting offset. Robots do not
talk to each other through ROS topics, so ROS network settings do not matter between robots.

**Without ROS.** Implement the class in `backend/hal/hardware_template.py` and pass it to `AgentNode`, as
`backend/agents/node.py` does with `RemoteDriver`.

**With Docker.** `docker/Dockerfile` is meant for the simulated warehouse and the dashboard. It has not been built.

## 7. The map

`backend/environment/layout.py` generates the warehouse from the `warehouse` section of the config: aisles, racks, stations
and chargers on a 1 m grid. `configs/README.md` shows the
layouts and settings. A real building with another structure needs its own layout class.

## 8. Bring-up in stages

Do not skip a stage. Keep a person at the hardware stop throughout.

| Stage | Setup | Go on when |
|---|---|---|
| 1 | Wheels off the ground | Wheels turn the right way. They stop when the agent is killed when odometry is unplugged and when the lidar is unplugged |
| 2 | One robot, `cruise_speed: 0.3`, open floor | It stops before a box placed in its way, 20 of 20 times |
| 3 | One robot, all routes | It never touches a rack, and the position error is below 5 cm |
| 4 | Two robots, 0.3 m/s, head-on and crossing | One always gives way |
| 5 | Same, with one robot's Wi-Fi switched off | Both still stop in time |
| 6 | Three robots with jobs | An hour without intervention |
| 7 | Raise the speed in steps of 0.3 m/s | Repeat stages 2, 4 and 5 at each step |

## 9. Watch the resources

```bash
top -p $(pgrep -d, -f edge_amr)       # CPU and memory
vcgencmd measure_temp               # Raspberry Pi
tegrastats                          # Jetson
```

The dashboard also shows each agent's CPU load, memory and slowest step. One step must stay well below 50 ms. Times measured
on the Mac say nothing about a Raspberry Pi.

To watch real robots:

```bash
python -m backend.gateway.app --robot R01=192.168.10.11:9101 --robot R02=192.168.10.12:9101
```

## 10. Jobs for real robots

There is no connection to a warehouse management system. `backend/task_allocation/source.py` shows the message that
announces a job. A bridge would send it to at least one robot; the robots pass it on.

## 11. Before use around people

This software is not certified. Driverless industrial trucks fall under standards such as ISO 3691-4, which demand a risk
assessment, safety-rated sensors and safety-rated stopping.
