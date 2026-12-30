# Phase 10: Integration

## 1. What this phase delivers

One command starts the whole distributed system: `python -m backend.main dashboard --robots 5 --tasks 25`. It runs one
process per robot, the simulated warehouse and the gateway.

## 2. Two ways to run the same robot software

| | Lockstep | Distributed |
|---|---|---|
| Robots | Objects in one process | One operating-system process each |
| Messages | Bytes over a simulated radio | Bytes over real UDP sockets |
| Time | Simulated, faster than real time | Real time |
| Repeatable | Exactly, for a given seed | No |
| Used for | Experiments and most tests | Dashboard, deployment |

`RobotAgent` is the same class in both. It receives a sensor frame and packets, and returns a command and packets.

## 3. Which test covers which requirement

| Requirement | Test |
|---|---|
| Robots work without any central program | `test_operator.py::test_fleet_works_without_the_gateway` |
| Emergency stop reaches everybody, work resumes | `test_operator.py::test_emergency_stop_halts_everybody_and_work_resumes` |
| Blocked aisle leads to a new route and peers learn of it | `test_coordination.py::test_blocked_aisle_causes_a_reroute_and_peers_are_told` |
| Deadlock is resolved | `test_coordination.py::test_circular_wait_is_detected_and_resolved` |
| Safe with no communication | `test_coordination.py::test_head_on_without_any_communication` |
| Work continues during a partition | `test_tasks.py::test_jobs_are_delivered_during_a_partition` |
| A failed robot's job is taken over | `test_tasks.py::test_job_of_a_failed_robot_is_taken_over` |
| Dashboard controls work end to end | `test_operator.py::test_dashboard_end_to_end` |
| Robots outside the simulator can be watched | `test_operator.py::test_gateway_can_watch_robots_outside_the_simulator` |

## 4. Files changed

| File | Change |
|---|---|
| `backend/main.py` | `dashboard` command: starts both programs and stops both on Ctrl+C |
| `backend/gateway/app.py` | `--robot` option |
| `backend/communication/udp.py` | `parse_address`, moved here from `node.py` |
| `check.sh` | Also checks the ROS 2 folder's style |

## 5. Known limit

All robot processes were run on one computer. Communication between separate computers over Wi-Fi has not been tested.
