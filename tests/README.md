# Tests

```bash
./check.sh                      # Windows: check.bat. Everything, side by side, with style and type checks
pytest tests/test_planning.py   # one file
```

| File | Covers |
|---|---|
| `test_core.py` | Settings, geometry, clocks, random streams |
| `test_environment.py` | Map, stations, every layout file, moving obstacles |
| `test_people.py` | People never pass through racks, obstacles, robots or each other |
| `test_simulation.py` | Motion, contacts, sensors, battery, faults, repeatability |
| `test_agent.py` | A single robot: position, driving, obstacles |
| `test_communication.py` | Packets, loss, peers, simulated radio |
| `test_planning.py` | A*, D* Lite, SIPP, reservations |
| `test_right_of_way.py` | Cell claims, deadlock detection, prediction, ORCA |
| `test_coordination.py` | Robots meeting each other, head-on and at crossings |
| `test_tasks.py` | Auction, job records, energy, whole fleets |
| `test_learning.py` | The learned policy cannot change safety |
| `test_operator.py` | Emergency stop, zones, dashboard server from end to end |
| `test_guides.py` | The examples in all guides give the printed answers |
| `test_distributed.py` | Real processes and sockets |
| `test_system.py` | Differences between Windows, macOS and Linux: stopping programs, sockets, scripts, file names |
| `test_ros_convert.py` | ROS 2 conversions, against stand-in modules |

`test_distributed.py` and `test_operator.py` run in real time, so they need a computer that is not busy.
