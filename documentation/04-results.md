# Results of All Tests and Simulations

<!-- Written by experiments/results.py. Do not edit. -->

This document lists everything that was run: the automated tests, every trial of the main evaluation and the smaller studies. All results are from simulation. No physical robot was used.

## 1. Automated tests

**279 of 279 tests passed** in the last recorded run of `./check.sh`. A test marked with a number of cases runs once for each set of inputs.

| Area | Covers | Passed | Seconds |
|---|---|---|---|
| Robot software | localization, perception, shield, tracker, explanations | 35 / 35 | 13 |
| Communication | packets, stale messages, silent peers, radio model, UDP | 19 / 19 | 2 |
| Coordination | whole robots meeting in the warehouse | 20 / 20 | 41 |
| Foundations | settings, random numbers, clocks, geometry | 22 / 22 | 1 |
| Separate processes | real processes and real network sockets | 17 / 17 | 10 |
| Environment | floor plan, zones, stations, all layout files | 20 / 20 | 0 |
| Guides | the examples printed in the documents | 13 / 13 | 7 |
| Learning | the learned policy cannot break safety | 2 / 2 | 49 |
| Operator and dashboard | emergency stop, zones, live controls, gateway | 26 / 26 | 51 |
| People | walking around racks, obstacles and robots | 13 / 13 | 14 |
| Planning | A*, D* Lite and SIPP against slow but simple reference methods | 11 / 11 | 3 |
| Right-of-way | claims, deadlocks, prediction, ORCA | 19 / 19 | 6 |
| ROS 2 conversions | with stand-in ROS modules; ROS 2 was not available | 11 / 11 | 0 |
| Simulator | motion, collisions, battery, sensors, repeatability | 27 / 27 | 4 |
| Operating systems | Windows, macOS, Linux: stopping programs, sockets, scripts | 6 / 6 | 1 |
| Jobs and energy | record merging, auction, charging, failures | 18 / 18 | 128 |

The time depends on how busy the computer is.

### Robot software: `tests/test_agent.py`

| What is checked | Result |
|---|---|
| Uncertainty grows with motion and shrinks at a marker | passed |
| Outlier marker is rejected but persistent disagreement resets | passed |
| Heading wraps correctly | passed |
| Scan matching corrects a wrong pose | passed |
| Scan matching ignores objects that are not on the plan | passed |
| Safe speed inverts stopping distance | passed |
| Path must be connected | passed |
| Tracker never passes its limit | passed |
| Blocked cell is found and cleared | passed |
| Known peers are not blockages | passed |
| Three agents complete routes on estimated pose | passed |
| Shield stops before an unseen pallet | passed |
| Shield prevents head on collision without communication | passed |
| Shield stops for a crossing person | passed |
| Agent pair run is repeatable | passed |
| Decision text comes from values | passed |
| Hardware template does not pretend to work | passed |
| Actions through the actuator command | passed |
| Wrong types are refused on arrival (16 cases) | passed |
| Unheard decisions do not pile up | passed |

### Communication: `tests/test_communication.py`

| What is checked | Result |
|---|---|
| Round trip | passed |
| Garbage never crashes | passed |
| Tampering wrong key and oversize are rejected | passed |
| Old duplicate and pre restart packets are rejected | passed |
| Late packets are found without synchronized clocks (3 cases) | passed |
| Link states follow silence and recover | passed |
| Radio numbers packets and survives garbage | passed |
| Loss rate and burst length (3 cases) | passed |
| Delay and no same tick delivery | passed |
| Partition radio and dead zone | passed |
| Udp loopback and dead peer | passed |
| Floats survive exactly | passed |
| Clock drift and a bad first impression do not cut a peer off | passed |
| An impossible port is refused | passed |
| A robot that restarts and falls silent is still missed | passed |

### Coordination: `tests/test_coordination.py`

| What is checked | Result |
|---|---|
| Head on through the same aisle (2 cases) | passed |
| Crossing at an intersection | passed |
| Blocked aisle causes a reroute and peers are told | passed |
| Reopened aisle is used again | passed |
| Circular wait is detected and resolved | passed |
| Time aware planning avoids the same deadlock | passed |
| Robot exits a bay while another waits for it | passed |
| Head on without any communication | passed |
| Dead robot is avoided and its position is shared | passed |
| Person walking in the lane | passed |
| Faulty peer messages cannot crash a robot | passed |
| Crowd has no collisions and keeps moving (2 cases) | passed |
| A moving robot keeps the cells it cannot avoid | passed |
| Whole fleet run is repeatable | passed |
| Robot that restarts between cells does not cut the corner (4 cases) | passed |

### Foundations: `tests/test_core.py`

| What is checked | Result |
|---|---|
| Bad config is rejected (9 cases) | passed |
| Missing key and missing file are rejected | passed |
| Override changes only the named value | passed |
| Random streams are repeatable and independent | passed |
| Virtual clock does not drift | passed |
| Wrap angle | passed |
| Approach never overshoots | passed |
| Raycast grid known distances | passed |
| Raycast grid matches fine stepping | passed |
| Raycast discs | passed |
| Numbers that are no numbers are rejected (3 cases) | passed |
| Repeated section and wrong encoding are rejected | passed |

### Separate processes: `tests/test_distributed.py`

| What is checked | Result |
|---|---|
| Frame survives the wire | passed |
| Simulated partition is noticed and heals | passed |
| Restarted robot is accepted again | passed |
| Three processes talk directly and notice a killed one | passed |
| Beams that hit nothing stay so on the wire | passed |
| Impossible commands do not stop the server (4 cases) | passed |
| Bad requests are refused and change nothing (6 cases) | passed |
| More robots than parking bays are refused | passed |
| A robot repaired during a pause is started again | passed |

### Environment: `tests/test_environment.py`

| What is checked | Result |
|---|---|
| Every free cell is reachable and in exactly one zone (5 cases) | passed |
| Aisles are one robot wide | passed |
| Every aisle has floor markers | passed |
| Stations match config and fit twenty robots | passed |
| Too many stations is rejected | passed |
| Centre and cell at are inverse | passed |
| Moving obstacle patrols and yields | passed |
| Every layout file builds a connected hall (8 cases) | passed |
| Settings files can extend each other | passed |

### Guides: `tests/test_guides.py`

| What is checked | Result |
|---|---|
| There are examples | passed |
| Examples give the printed answers (12 cases) | passed |

### Learning: `tests/test_learning.py`

| What is checked | Result |
|---|---|
| Zero weights change nothing | passed |
| Extreme weights stay safe | passed |

### Operator and dashboard: `tests/test_operator.py`

| What is checked | Result |
|---|---|
| Emergency stop halts everybody and work resumes | passed |
| Stop reaches a robot that cannot hear the operator | passed |
| Restricted zone is not entered and can be left | passed |
| Rules keep the newest version whoever repeats it | passed |
| Other websites are refused | passed |
| Dashboard end to end | passed |
| Fleet works without the gateway | passed |
| Gateway can watch robots outside the simulator | passed |
| Gateway survives without a warehouse | passed |
| Nothing appears inside the braking distance | passed |
| Stop works after the dashboard server was restarted | passed |
| Restarted dashboard server learns the rules in force | passed |
| Garbage on the control connection is ignored (8 cases) | passed |
| Wrong operator requests are refused and change nothing | passed |
| Too many zones for one packet are refused | passed |
| A browser that sends bytes does no harm | passed |
| A browser that stopped reading is disconnected | passed |
| Robots may be given by name | passed |
| Decision numbers keep growing after a restart | passed |

### People: `tests/test_people.py`

| What is checked | Result |
|---|---|
| Person walks around the racks and back | passed |
| Random walks never touch anything (4 cases) | passed |
| Dropped obstacle is walked around | passed |
| Two people meeting in an aisle do not stand there for ever | passed |
| Person goes around a robot that stands in the lane | passed |
| Even a careless obstacle cannot enter a rack | passed |
| Places without a connection are refused | passed |
| People let approaching robots pass | passed |
| People among a working fleet | passed |
| Person turns back if the goal is blocked | passed |

### Planning: `tests/test_planning.py`

| What is checked | Result |
|---|---|
| Astar cost is optimal | passed |
| Astar avoids blocked cells and reports no route | passed |
| Keep right preference | passed |
| Dstar lite matches reference through random changes | passed |
| Dstar lite repairs with less work than searching again | passed |
| Sipp equals astar when nobody else is there | passed |
| Sipp arrival is optimal against brute force | passed |
| Prioritized plans never overlap | passed |
| Two robots cannot swap in an aisle | passed |
| Goal must stay free long enough | passed |
| Free intervals | passed |

### Right-of-way: `tests/test_right_of_way.py`

| What is checked | Result |
|---|---|
| No two robots ever hold the same resource | passed |
| Higher score wins and ties go to the first id | passed |
| A cell taken twice during a split is given back by one (3 cases) | passed |
| A robot at the far end of a long aisle must answer too | passed |
| Nothing is granted before the peer has answered | passed |
| Aisles admit followers but not oncoming robots | passed |
| Claims behind a refused one are withdrawn | passed |
| Waiting raises the score and silent peers do not block | passed |
| Find cycle | passed |
| Find cycle against reachability | passed |
| Every member chooses the same victim | passed |
| Monitor ignores a momentary cycle | passed |
| Time to collision | passed |
| Time to collision against stepping | passed |
| Risk is high on a crossing course and an upper bound | passed |
| Orca leaves a free robot alone and avoids a head on one | passed |
| Orca never exceeds the speed limit | passed |

### ROS 2 conversions: `tests/test_ros_convert.py`

| What is checked | Result |
|---|---|
| Yaw | passed |
| Odometry becomes relative motion | passed |
| Pose uncertainty | passed |
| Scan starts ahead and keeps the nearest obstacle | passed |
| An object too close to measure is not free space | passed |
| Node drives only while its sensors are alive (2 cases) | passed |
| Node does not drive before the first scan | passed |
| Motion before the first absolute pose is not counted twice | passed |
| Node stops the wheels when it is ended (2 cases) | passed |

### Simulator: `tests/test_simulation.py`

| What is checked | Result |
|---|---|
| Stopping distance matches the formula | passed |
| Limits and no teleporting | passed |
| Arc integration closes a circle | passed |
| Battery model | passed |
| Head on collision is detected once | passed |
| Near miss without collision | passed |
| Robots passing in a cross aisle are not a near miss | passed |
| Rack collision stops the robot | passed |
| Obstacle collision when the obstacle does not yield | passed |
| Close pair filter changes nothing | passed |
| Failed robot brakes ignores commands and goes silent | passed |
| Empty battery is a failure | passed |
| Charging only at a charger and stops on leaving | passed |
| Only one robot can pick an item | passed |
| Moving robot cannot pick | passed |
| Invalid scene changes are rejected | passed |
| Scan sees robots and new blockages but not itself | passed |
| Odometry error is unbiased and grows | passed |
| Marker fixes once per visit with configured dropout | passed |
| Same seed is bit identical and drivers arrive | passed |
| Adding a robot does not change another robots noise | passed |
| Scan rate and fault timing | passed |
| A scheduled pallet waits until the robot has passed | passed |
| Unknown fault is rejected | passed |
| Trace csv | passed |
| Only simulation side code imports the simulator | passed |
| A pallet that is cleared while it waits is never dropped | passed |

### Operating systems: `tests/test_system.py`

| What is checked | Result |
|---|---|
| A stopped program can clean up | passed |
| A program that does not listen is ended by force | passed |
| Peak memory is plausible | passed |
| Receiving goes on after a peer has ended | passed |
| Every script exists for every system | passed |
| File names work on windows | passed |

### Jobs and energy: `tests/test_tasks.py`

| What is checked | Result |
|---|---|
| Merging gives the same record in any order | passed |
| Precedence rules | passed |
| Records survive packing and keep their local times | passed |
| Every record is repeated eventually | passed |
| No two robots claim the same task when bids are known | passed |
| Nearest idle gives each robot a different task | passed |
| Travel time field matches forward search | passed |
| All jobs are delivered once (3 cases) | passed |
| Jobs are delivered during a partition | passed |
| Job of a failed robot is taken over | passed |
| Load on a failed robot is reported as stranded not as done | passed |
| Energy estimate is on the safe side | passed |
| Low batteries are charged and the jobs still get done | passed |
| No robot runs empty in a long shift | passed |
| A quick restart does not lose the job | passed |
| A loaded robot takes no job before it knows its own | passed |

## 2. Main evaluation

**624 of 624 planned trials are finished.** Together they cover 667 robot-hours of simulated driving with 0 contacts between robots or with racks, all methods included.

A trial is one shift: a fleet delivers 6 jobs per robot. Every method gets the same map, starting places, jobs and random numbers.

| Short name | Method |
|---|---|
| P | Proposed: negotiation + auction |
| B0 | Baseline: stop-and-wait + nearest idle robot |
| B1 | Central planner with full information |
| P- | Negotiation + nearest idle robot |
| B0+ | Stop-and-wait + auction |

### Progress

| Condition | Robots | Finished | Planned |
|---|---|---|---|
| nominal | 10 | 150 | 150 |
| nominal | 5 | 150 | 150 |
| nominal | 3 | 150 | 150 |
| blocked aisles | 10 | 20 | 20 |
| loss 10% | 10 | 20 | 20 |
| loss 30% | 10 | 20 | 20 |
| loss 50% | 10 | 20 | 20 |
| partition | 10 | 20 | 20 |
| robot failure | 10 | 20 | 20 |
| low battery | 10 | 20 | 20 |
| coordinator failure | 10 | 10 | 10 |
| nominal | 20 | 24 | 24 |

### Nominal, 10 robots

| Measure (mean unless stated) | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| Trials | 30 | 30 | 30 | 30 | 30 |
| Not finished within 1,200 s | 0 | 0 | 0 | 0 | 0 |
| Total time, s | 422 | 469 | 462 | 442 | 476 |
| Mean time per job, s | 209 | 237 | 220 | 227 | 232 |
| Jobs per hour | 513 | 466 | 469 | 489 | 471 |
| Distance, m | 2804 | 3090 | 2800 | 3179 | 2770 |
| Energy, Wh | 87.7 | 96.0 | 93.4 | 93.7 | 94.0 |
| Utilization | 0.89 | 0.91 | 0.89 | 0.91 | 0.89 |
| Contacts between robots, all trials | 0 | 0 | 0 | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 | 0 | 0 | 0 |
| Near misses, all trials | 0 | 0 | 0 | 1 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 | 0 | 0 | 0 |
| Deadlocks per trial | 8.4 | 0.0 | 11.6 | 4.9 | 0.0 |
| Deadlock recovery, s | 0.21 | - | 0.33 | 0.47 | - |
| Reroutes per trial | 27.4 | 21.8 | 100.2 | 31.2 | 36.4 |
| Traffic per robot, kbit/s | 461 | 452 | 593 | 464 | 446 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 30 | 8.9% | 5.7 to 12.5% | 1.7e-06 | 26 |
| P | B1 | 30 | 8.4% | 6.2 to 10.8% | 8e-08 | 28 |
| P | P- | 30 | 4.5% | 2.5 to 6.4% | 0.00023 | 24 |
| P | B0+ | 30 | 7.8% | 3.6 to 13.0% | 0.00034 | 24 |
| P- | B0 | 30 | 4.4% | 1.4 to 8.3% | 0.0031 | 22 |
| B0+ | B0 | 30 | -2.7% | -15.1 to 5.7% | 0.45 | 18 |

### Nominal, 5 robots

| Measure (mean unless stated) | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| Trials | 30 | 30 | 30 | 30 | 30 |
| Not finished within 1,200 s | 0 | 0 | 0 | 0 | 0 |
| Total time, s | 371 | 403 | 375 | 396 | 381 |
| Mean time per job, s | 187 | 211 | 185 | 210 | 190 |
| Jobs per hour | 292 | 269 | 289 | 273 | 285 |
| Distance, m | 1317 | 1496 | 1297 | 1511 | 1312 |
| Energy, Wh | 39.2 | 42.5 | 39.2 | 42.5 | 39.6 |
| Utilization | 0.92 | 0.92 | 0.92 | 0.93 | 0.92 |
| Contacts between robots, all trials | 0 | 0 | 0 | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 | 0 | 0 | 0 |
| Near misses, all trials | 0 | 0 | 0 | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 | 0 | 0 | 0 |
| Deadlocks per trial | 1.6 | 0.0 | 2.1 | 1.1 | 0.0 |
| Deadlock recovery, s | 0.31 | - | 0.35 | 0.17 | - |
| Reroutes per trial | 4.1 | 2.2 | 12.9 | 4.8 | 3.2 |
| Traffic per robot, kbit/s | 219 | 218 | 306 | 220 | 217 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 30 | 7.8% | 6.0 to 9.7% | 2.6e-08 | 29 |
| P | B1 | 30 | 1.0% | -1.2 to 3.0% | 0.24 | 18 |
| P | P- | 30 | 6.3% | 4.4 to 8.2% | 2.2e-05 | 25 |
| P | B0+ | 30 | 2.4% | 0.6 to 4.3% | 0.019 | 19 |
| P- | B0 | 30 | 1.5% | -0.4 to 3.3% | 0.18 | 15 |
| B0+ | B0 | 30 | 5.3% | 2.8 to 7.8% | 0.00034 | 23 |

### Nominal, 3 robots

| Measure (mean unless stated) | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| Trials | 30 | 30 | 30 | 30 | 30 |
| Not finished within 1,200 s | 0 | 0 | 0 | 0 | 0 |
| Total time, s | 360 | 380 | 357 | 377 | 361 |
| Mean time per job, s | 184 | 205 | 182 | 205 | 183 |
| Jobs per hour | 181 | 171 | 182 | 172 | 180 |
| Distance, m | 798 | 891 | 783 | 887 | 798 |
| Energy, Wh | 22.9 | 24.4 | 22.7 | 24.3 | 22.9 |
| Utilization | 0.93 | 0.94 | 0.94 | 0.94 | 0.93 |
| Contacts between robots, all trials | 0 | 0 | 0 | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 | 0 | 0 | 0 |
| Near misses, all trials | 0 | 0 | 0 | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 | 0 | 0 | 0 |
| Deadlocks per trial | 0.5 | 0.0 | 0.6 | 0.3 | 0.0 |
| Deadlock recovery, s | 0.14 | - | 0.15 | 0.20 | - |
| Reroutes per trial | 1.3 | 0.6 | 3.4 | 1.4 | 0.8 |
| Traffic per robot, kbit/s | 138 | 138 | 208 | 138 | 138 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 30 | 5.1% | 2.7 to 7.4% | 0.00021 | 25 |
| P | B1 | 30 | -1.0% | -3.1 to 1.1% | 0.44 | 13 |
| P | P- | 30 | 4.4% | 2.3 to 6.5% | 0.00019 | 25 |
| P | B0+ | 30 | 0.3% | -1.3 to 1.9% | 0.97 | 13 |
| P- | B0 | 30 | 0.7% | -0.7 to 2.3% | 1.0 | 15 |
| B0+ | B0 | 30 | 4.6% | 2.0 to 7.3% | 0.0016 | 23 |

### Blocked aisles, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 0 | 3 |
| Total time, s | 427 | 695 |
| Mean time per job, s | 214 | 239 |
| Jobs per hour | 507 | 369 |
| Distance, m | 2863 | 3183 |
| Energy, Wh | 89.2 | 122.6 |
| Utilization | 0.90 | 0.74 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 6.2 | 0.0 |
| Deadlock recovery, s | 0.21 | - |
| Reroutes per trial | 29.4 | 18.6 |
| Traffic per robot, kbit/s | 464 | 443 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | 26.8% | 11.4 to 43.2% | 0.002 | 10 |

### Loss 10%, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 0 | 0 |
| Total time, s | 421 | 449 |
| Mean time per job, s | 211 | 232 |
| Jobs per hour | 513 | 481 |
| Distance, m | 2849 | 3133 |
| Energy, Wh | 88.4 | 94.5 |
| Utilization | 0.90 | 0.91 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 7.1 | 0.0 |
| Deadlock recovery, s | 0.21 | - |
| Reroutes per trial | 29.7 | 9.6 |
| Traffic per robot, kbit/s | 464 | 455 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | 6.2% | 3.4 to 9.3% | 0.0039 | 9 |

### Loss 30%, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 0 | 0 |
| Total time, s | 425 | 468 |
| Mean time per job, s | 209 | 242 |
| Jobs per hour | 509 | 462 |
| Distance, m | 2814 | 3164 |
| Energy, Wh | 92.8 | 101.9 |
| Utilization | 0.89 | 0.91 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 1 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 7.5 | 0.0 |
| Deadlock recovery, s | 0.48 | - |
| Reroutes per trial | 27.1 | 16.6 |
| Traffic per robot, kbit/s | 463 | 455 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | 9.0% | 5.6 to 11.9% | 0.0098 | 8 |

### Loss 50%, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 0 | 0 |
| Total time, s | 427 | 470 |
| Mean time per job, s | 217 | 246 |
| Jobs per hour | 507 | 461 |
| Distance, m | 2772 | 3139 |
| Energy, Wh | 101.6 | 111.9 |
| Utilization | 0.91 | 0.92 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 8.0 | 0.0 |
| Deadlock recovery, s | 0.65 | - |
| Reroutes per trial | 32.1 | 15.9 |
| Traffic per robot, kbit/s | 464 | 455 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | 8.9% | 5.4 to 12.3% | 0.0039 | 9 |

### Partition, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 1 | 0 |
| Total time, s | 517 | 511 |
| Mean time per job, s | 228 | 262 |
| Jobs per hour | 456 | 425 |
| Distance, m | 2926 | 3273 |
| Energy, Wh | 100.3 | 102.6 |
| Utilization | 0.90 | 0.90 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 8 | 8 |
| Cells held by two robots, control steps in all trials | 22291 | 40 |
| Deadlocks per trial | 39.0 | 0.0 |
| Deadlock recovery, s | 0.31 | - |
| Reroutes per trial | 98.0 | 51.8 |
| Traffic per robot, kbit/s | 454 | 447 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | -3.2% | -39.0 to 17.3% | 0.084 | 9 |

### Robot failure, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 5 | 4 |
| Total time, s | 869 | 837 |
| Mean time per job, s | 256 | 295 |
| Jobs per hour | 285 | 286 |
| Distance, m | 2858 | 3202 |
| Energy, Wh | 132.4 | 131.4 |
| Utilization | 0.71 | 0.77 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 3 | 1 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 6.8 | 0.0 |
| Deadlock recovery, s | 0.24 | - |
| Reroutes per trial | 33.1 | 23.3 |
| Traffic per robot, kbit/s | 394 | 391 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | -22.8% | -66.0 to 19.2% | 0.82 | 5 |

### Low battery, 10 robots

| Measure (mean unless stated) | P | B0 |
|---|---|---|
| Trials | 10 | 10 |
| Not finished within 1,200 s | 0 | 0 |
| Total time, s | 425 | 708 |
| Mean time per job, s | 212 | 345 |
| Jobs per hour | 509 | 306 |
| Distance, m | 2815 | 3488 |
| Energy, Wh | 86.5 | 109.8 |
| Utilization | 0.89 | 0.57 |
| Contacts between robots, all trials | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 |
| Near misses, all trials | 0 | 0 |
| Cells held by two robots, control steps in all trials | 0 | 0 |
| Deadlocks per trial | 9.0 | 0.0 |
| Deadlock recovery, s | 0.20 | - |
| Reroutes per trial | 30.1 | 13.5 |
| Traffic per robot, kbit/s | 462 | 434 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 10 | 39.9% | 37.8 to 41.9% | 0.002 | 10 |

### Coordinator failure, 10 robots

| Measure (mean unless stated) | B1 |
|---|---|
| Trials | 10 |
| Not finished within 1,200 s | 10 |
| Total time, s | 1200 |
| Mean time per job, s | 57 |
| Jobs per hour | 39 |
| Distance, m | 467 |
| Energy, Wh | 140.8 |
| Utilization | 1.00 |
| Contacts between robots, all trials | 0 |
| Contacts with racks, all trials | 0 |
| Near misses, all trials | 0 |
| Cells held by two robots, control steps in all trials | 0 |
| Deadlocks per trial | 0.9 |
| Deadlock recovery, s | 0.13 |
| Reroutes per trial | 3.9 |
| Traffic per robot, kbit/s | 453 |

### Nominal, 20 robots

| Measure (mean unless stated) | P | B0 | B1 |
|---|---|---|---|
| Trials | 8 | 8 | 8 |
| Not finished within 1,200 s | 0 | 7 | 0 |
| Total time, s | 531 | 1140 | 707 |
| Mean time per job, s | 263 | 311 | 338 |
| Jobs per hour | 815 | 286 | 622 |
| Distance, m | 6126 | 5530 | 6614 |
| Energy, Wh | 211.8 | 339.1 | 266.9 |
| Utilization | 0.87 | 0.94 | 0.87 |
| Contacts between robots, all trials | 0 | 0 | 0 |
| Contacts with racks, all trials | 0 | 0 | 0 |
| Near misses, all trials | 0 | 0 | 1 |
| Cells held by two robots, control steps in all trials | 0 | 0 | 0 |
| Deadlocks per trial | 38.2 | 0.0 | 76.2 |
| Deadlock recovery, s | 0.37 | - | 1.77 |
| Reroutes per trial | 178.5 | 1085.2 | 848.0 |
| Traffic per robot, kbit/s | 1147 | 1009 | 1380 |

| Method | Against | Pairs | Time saved | 95% interval | p | Won |
|---|---|---|---|---|---|---|
| P | B0 | 8 | 52.1% | 44.6 to 56.8% | 0.0078 | 8 |
| P | B1 | 8 | 23.8% | 18.8 to 29.5% | 0.0078 | 8 |

### Every trial

Total time in seconds. An asterisk marks a trial that did not finish.

**Nominal, 10 robots**

| Seed | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| 1 | 433 | 514 | 454 | 445 | 432 |
| 2 | 458 | 475 | 494 | 457 | 426 |
| 3 | 420 | 489 | 470 | 434 | 426 |
| 4 | 416 | 445 | 448 | 432 | 440 |
| 5 | 437 | 457 | 462 | 439 | 430 |
| 6 | 470 | 473 | 469 | 442 | 510 |
| 7 | 432 | 793 | 439 | 421 | 441 |
| 8 | 402 | 481 | 418 | 443 | 494 |
| 9 | 404 | 459 | 512 | 447 | 475 |
| 10 | 434 | 420 | 465 | 448 | 444 |
| 11 | 420 | 455 | 459 | 429 | 432 |
| 12 | 438 | 457 | 471 | 466 | 456 |
| 13 | 388 | 449 | 518 | 437 | 421 |
| 14 | 403 | 443 | 420 | 445 | 432 |
| 15 | 415 | 439 | 437 | 431 | 492 |
| 16 | 430 | 406 | 462 | 457 | 386 |
| 17 | 440 | 466 | 469 | 468 | 562 |
| 18 | 415 | 486 | 493 | 442 | 438 |
| 19 | 407 | 419 | 445 | 420 | 436 |
| 20 | 468 | 462 | 445 | 460 | 450 |
| 21 | 443 | 494 | 493 | 420 | 484 |
| 22 | 389 | 485 | 454 | 429 | 424 |
| 23 | 447 | 457 | 452 | 460 | 408 |
| 24 | 389 | 433 | 442 | 450 | 429 |
| 25 | 395 | 480 | 446 | 457 | 482 |
| 26 | 386 | 448 | 445 | 448 | 443 |
| 27 | 398 | 463 | 444 | 454 | 1191 |
| 28 | 417 | 424 | 525 | 422 | 452 |
| 29 | 463 | 453 | 495 | 446 | 488 |
| 30 | 413 | 444 | 422 | 419 | 455 |
| Median | 418 | 457 | 457 | 444 | 442 |
| Fastest | 386 | 406 | 418 | 419 | 386 |
| Slowest | 470 | 793 | 525 | 468 | 1191 |

**Nominal, 5 robots**

| Seed | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| 1 | 392 | 378 | 365 | 388 | 370 |
| 2 | 388 | 410 | 416 | 396 | 382 |
| 3 | 370 | 404 | 359 | 412 | 400 |
| 4 | 368 | 396 | 358 | 415 | 387 |
| 5 | 401 | 419 | 374 | 426 | 400 |
| 6 | 392 | 409 | 379 | 372 | 403 |
| 7 | 366 | 418 | 338 | 391 | 345 |
| 8 | 371 | 419 | 362 | 443 | 358 |
| 9 | 371 | 390 | 366 | 393 | 385 |
| 10 | 371 | 425 | 382 | 395 | 354 |
| 11 | 341 | 348 | 355 | 363 | 369 |
| 12 | 400 | 424 | 420 | 397 | 381 |
| 13 | 373 | 414 | 373 | 392 | 378 |
| 14 | 346 | 410 | 365 | 402 | 336 |
| 15 | 352 | 426 | 375 | 377 | 414 |
| 16 | 331 | 412 | 355 | 378 | 327 |
| 17 | 397 | 416 | 422 | 417 | 422 |
| 18 | 355 | 375 | 377 | 399 | 361 |
| 19 | 358 | 387 | 343 | 383 | 401 |
| 20 | 359 | 418 | 359 | 420 | 375 |
| 21 | 337 | 372 | 370 | 383 | 362 |
| 22 | 365 | 386 | 390 | 381 | 387 |
| 23 | 364 | 434 | 377 | 416 | 404 |
| 24 | 347 | 360 | 360 | 378 | 375 |
| 25 | 373 | 382 | 398 | 389 | 404 |
| 26 | 379 | 387 | 387 | 375 | 388 |
| 27 | 397 | 404 | 345 | 415 | 392 |
| 28 | 398 | 426 | 372 | 381 | 400 |
| 29 | 414 | 466 | 438 | 430 | 419 |
| 30 | 348 | 375 | 376 | 382 | 344 |
| Median | 371 | 410 | 372 | 393 | 383 |
| Fastest | 331 | 348 | 338 | 363 | 327 |
| Slowest | 414 | 466 | 438 | 443 | 422 |

**Nominal, 3 robots**

| Seed | P | B0 | B1 | P- | B0+ |
|---|---|---|---|---|---|
| 1 | 355 | 381 | 335 | 380 | 368 |
| 2 | 361 | 383 | 352 | 379 | 354 |
| 3 | 380 | 368 | 352 | 377 | 360 |
| 4 | 377 | 378 | 335 | 389 | 375 |
| 5 | 336 | 376 | 365 | 379 | 376 |
| 6 | 343 | 346 | 332 | 345 | 353 |
| 7 | 333 | 366 | 360 | 386 | 349 |
| 8 | 360 | 402 | 343 | 391 | 331 |
| 9 | 364 | 430 | 372 | 396 | 355 |
| 10 | 394 | 355 | 395 | 366 | 382 |
| 11 | 377 | 360 | 332 | 360 | 375 |
| 12 | 371 | 420 | 361 | 360 | 370 |
| 13 | 374 | 381 | 372 | 381 | 378 |
| 14 | 379 | 367 | 373 | 374 | 371 |
| 15 | 342 | 353 | 347 | 355 | 362 |
| 16 | 334 | 393 | 351 | 395 | 323 |
| 17 | 366 | 379 | 378 | 376 | 369 |
| 18 | 348 | 375 | 330 | 353 | 344 |
| 19 | 314 | 369 | 360 | 370 | 345 |
| 20 | 354 | 386 | 361 | 376 | 359 |
| 21 | 372 | 373 | 365 | 373 | 345 |
| 22 | 343 | 352 | 320 | 344 | 369 |
| 23 | 401 | 457 | 378 | 410 | 398 |
| 24 | 333 | 403 | 357 | 402 | 331 |
| 25 | 361 | 360 | 361 | 362 | 399 |
| 26 | 340 | 356 | 342 | 371 | 341 |
| 27 | 376 | 390 | 356 | 400 | 370 |
| 28 | 395 | 405 | 376 | 409 | 382 |
| 29 | 360 | 375 | 367 | 392 | 365 |
| 30 | 341 | 350 | 368 | 345 | 330 |
| Median | 360 | 376 | 360 | 377 | 364 |
| Fastest | 314 | 346 | 320 | 344 | 323 |
| Slowest | 401 | 457 | 395 | 410 | 399 |

**Blocked aisles, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 436 | 481 |
| 2 | 451 | 516 |
| 3 | 412 | 1200 (*) |
| 4 | 419 | 462 |
| 5 | 450 | 1200 (*) |
| 6 | 444 | 476 |
| 7 | 410 | 1200 (*) |
| 8 | 423 | 486 |
| 9 | 406 | 469 |
| 10 | 414 | 458 |
| Median | 421 | 484 |
| Fastest | 406 | 458 |
| Slowest | 451 | 1200 |

**Loss 10%, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 414 | 455 |
| 2 | 403 | 483 |
| 3 | 440 | 454 |
| 4 | 442 | 442 |
| 5 | 411 | 437 |
| 6 | 434 | 457 |
| 7 | 399 | 444 |
| 8 | 421 | 442 |
| 9 | 409 | 438 |
| 10 | 442 | 441 |
| Median | 417 | 443 |
| Fastest | 399 | 437 |
| Slowest | 442 | 483 |

**Loss 30%, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 428 | 484 |
| 2 | 425 | 482 |
| 3 | 420 | 494 |
| 4 | 411 | 439 |
| 5 | 427 | 466 |
| 6 | 474 | 474 |
| 7 | 424 | 424 |
| 8 | 417 | 464 |
| 9 | 410 | 479 |
| 10 | 417 | 476 |
| Median | 422 | 475 |
| Fastest | 410 | 424 |
| Slowest | 474 | 494 |

**Loss 50%, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 432 | 475 |
| 2 | 449 | 474 |
| 3 | 430 | 522 |
| 4 | 412 | 452 |
| 5 | 425 | 455 |
| 6 | 447 | 442 |
| 7 | 391 | 448 |
| 8 | 416 | 479 |
| 9 | 427 | 506 |
| 10 | 437 | 445 |
| Median | 429 | 465 |
| Fastest | 391 | 442 |
| Slowest | 449 | 522 |

**Partition, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 435 | 539 |
| 2 | 448 | 494 |
| 3 | 422 | 527 |
| 4 | 1200 (*) | 462 |
| 5 | 429 | 516 |
| 6 | 438 | 475 |
| 7 | 447 | 610 |
| 8 | 425 | 475 |
| 9 | 448 | 494 |
| 10 | 474 | 517 |
| Median | 443 | 505 |
| Fastest | 422 | 462 |
| Slowest | 1200 | 610 |

**Robot failure, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 518 | 1200 (*) |
| 2 | 598 | 1200 (*) |
| 3 | 1200 (*) | 654 |
| 4 | 552 | 607 |
| 5 | 1200 (*) | 534 |
| 6 | 518 | 583 |
| 7 | 501 | 1200 (*) |
| 8 | 1200 (*) | 618 |
| 9 | 1200 (*) | 569 |
| 10 | 1200 (*) | 1200 (*) |
| Median | 899 | 636 |
| Fastest | 501 | 534 |
| Slowest | 1200 | 1200 |

**Low battery, 10 robots**

| Seed | P | B0 |
|---|---|---|
| 1 | 426 | 761 |
| 2 | 429 | 732 |
| 3 | 402 | 698 |
| 4 | 416 | 671 |
| 5 | 435 | 674 |
| 6 | 472 | 764 |
| 7 | 426 | 661 |
| 8 | 402 | 700 |
| 9 | 408 | 737 |
| 10 | 433 | 684 |
| Median | 426 | 699 |
| Fastest | 402 | 661 |
| Slowest | 472 | 764 |

**Coordinator failure, 10 robots**

| Seed | B1 |
|---|---|
| 1 | 1200 (*) |
| 2 | 1200 (*) |
| 3 | 1200 (*) |
| 4 | 1200 (*) |
| 5 | 1200 (*) |
| 6 | 1200 (*) |
| 7 | 1200 (*) |
| 8 | 1200 (*) |
| 9 | 1200 (*) |
| 10 | 1200 (*) |
| Median | 1200 |
| Fastest | 1200 |
| Slowest | 1200 |

**Nominal, 20 robots**

| Seed | P | B0 | B1 |
|---|---|---|---|
| 1 | 513 | 1200 (*) | 635 |
| 2 | 494 | 1200 (*) | 611 |
| 3 | 520 | 1200 (*) | 683 |
| 4 | 527 | 1200 (*) | 610 |
| 5 | 569 | 1200 (*) | 716 |
| 6 | 584 | 1200 (*) | 877 |
| 7 | 523 | 720 | 863 |
| 8 | 523 | 1200 (*) | 659 |
| Median | 523 | 1200 | 671 |
| Fastest | 494 | 720 | 610 |
| Slowest | 584 | 1200 | 877 |

## 3. Other simulations

### Layouts

One run of the proposed method in each hall. It shows that the fleet works there, not that it is faster than another method. Near misses in all runs together: 0.

| Layout | Size, m | Storage places | Robots | Jobs | Time, s | Contacts | Deadlocks |
|---|---|---|---|---|---|---|---|
| default | 39 × 24 | 176 | 6 | 24/24 | 261 | 0 | 0 |
| large | 57 × 34 | 408 | 6 | 24/24 | 314 | 0 | 0 |
| long-aisles | 39 × 22 | 176 | 6 | 24/24 | 250 | 0 | 1 |
| narrow-lanes | 37 × 21 | 176 | 6 | 24/24 | 267 | 0 | 3 |
| outbound-only | 39 × 24 | 176 | 6 | 24/24 | 270 | 0 | 0 |
| short-aisles | 39 × 28 | 176 | 6 | 24/24 | 276 | 0 | 0 |
| single-racks | 37 × 24 | 256 | 6 | 24/24 | 253 | 0 | 1 |
| small | 15 × 11 | 15 | 3 | 12/12 | 188 | 0 | 3 |
| wide-lanes | 41 × 27 | 176 | 6 | 24/24 | 257 | 0 | 1 |

### ORCA alone

Limit 60 s. Because of the last two cases, ORCA is not used in the project.

| Case | Arrived | Seconds |
|---|---|---|
| open floor, 2 robots swap sides | 100% | 8.4 |
| open floor, 4 robots swap sides | 100% | 10.9 |
| open floor, 8 robots swap sides | 100% | 19.7 |
| open floor, 12 robots swap sides | 0% | 60.0 |
| 1 m aisle, 2 robots head-on | 0% | 60.0 |

### Learned priorities

Training with 10 robots, 5 of 5 generations. Each tries 12 sets of weights on three new seeds. The best of 12 always looks good by luck, so only the test on 20 unseen seeds counts.

| Generation | Best saving, s | Mean saving, s |
|---|---|---|
| 1 | 19.0 | 3.6 |
| 2 | 15.4 | 7.8 |
| 3 | -1.8 | -9.3 |
| 4 | 9.6 | 1.6 |
| 5 | 13.0 | 3.5 |

**Test on 20 unseen seeds:** mean saving 4.0 s, standard deviation 22.8 s, faster in 11.

### Single measurements

Stress runs, people, localization, planner speed, network and tuning, from the evidence log. The log also names the command for each.

**Phase 2: simulator**

| ID | Result |
|---|---|
| E2.1 | Two runs with the same seed are bit-identical |
| E2.2 | Stopping distance from 1.5 m/s is within 2 cm of v²/2a = 1.125 m |
| E2.3 | Demo digest at seed 1 starts `c04b3af1c47c4721` |
| E2.4 | Speed without agents, in simulated seconds per real second: 256 (3 robots), 181 (5), 106 (10), 57 (20) |

**Phase 3: onboard software**

| ID | Result |
|---|---|
| E3.1 | Localization error over 40 seeds (51,776 samples, 65 s route each): RMS 0.0049 m, 95th percentile 0.0101 m, max 0.0363 m; 0 rack collisions |
| E3.2 | Before lidar map matching, 3 of 12 seeds stopped short of a narrow entrance and never finished, with lateral error up to 0.12 m. After: 12 of 12 finished |
| E3.3 | The shield alone, with no messages, prevented a collision with an unseen pallet, a head-on robot and a crossing person |

**Phase 4: communication**

| ID | Result |
|---|---|
| E4.1 | Three robot processes noticed a killed peer and a full partition, and recovered after it healed |
| E4.2 | Loopback UDP round trip between processes, 150 bytes: median 29 us, 99th percentile 135 us, 0 of 3,000 lost. Says nothing about Wi-Fi |
| E4.3 | 3 robot processes for 8 s in real time: 0 of 160 control ticks late |

**Phase 5: planning**

| ID | Result |
|---|---|
| E5.1 | A* cost equals uniform-cost search; D* Lite distances equal breadth-first search after 300 random map changes; SIPP arrival times equal brute-force time-step search |
| E5.2 | Measured travel time over 200 drives: 0.672 s per cell + 2.670 s per corner + 1.649 s fixed; fit error RMS 0.170 s |
| E5.3 | Median computing time: A* 0.18 ms, D* Lite 0.46 ms for a new goal and 0.17 ms for a repair, SIPP with 19 peers 0.40 ms |
| E5.4 | D* Lite repair expanded 9 cells against 40 for a new search (medians) |
| E5.5 | On an unobstructed map, guiding SIPP with D* Lite did **not** reduce its search (52 expansions either way) and was slightly slower (0.40 against 0.31 ms) |

**Phase 6: right-of-way and deadlock**

| ID | Result |
|---|---|
| E6.1 | No cell ever had two holders in 150 random protocol runs with 2 to 5 robots and up to 70% packet loss |
| E6.2 | Random-destination traffic, 2 seeds of 80 s per condition, visits completed: 20 robots 77 against 64 for stop-and-wait; 10 robots 50 against 49. Too few trials for a claim about size; Phase 11 does that |
| E6.3 | 0 robot and 0 rack collisions in all ten conditions of E6.2, including 50% burst loss, a 60 s partition, a disabled radio and a dead robot |
| E6.4 | ORCA alone: all arrived for 2, 4 and 8 robots on an open floor; none within 60 s for 12 robots or for 2 robots head-on in a 1 m aisle |
| E6.5 | 20 robots, 3 seeds of 60 s, share of robot time spent waiting for others: about 10% proposed, about 19% stop-and-wait (before the last fixes) |

**Phase 7: allocation and tuning**

| ID | Result |
|---|---|
| E7.1 | 10 robots, seeds 101-106: total 409 s proposed, 460 s stop-and-wait; mean per job 205 and 238 s. Measured before the bay rule |
| E7.2 | Bay rule, same seeds: total 412 s, deadlocks 34 instead of 48. Kept for fewer deadlocks, not for speed |
| E7.3 | 10 robots, seeds 101-105, no variant clearly better: as configured 422 s; switch gain 1 s 426 s; keep-right penalty 0.1 426 s; stronger crowding in bids 421 s. Defaults kept |
| E7.4 | Looking 4 cells ahead 419 s against 412 s on seeds 101-106: no better |
| E7.5 | Without any traffic, the auction would need about 335 s and oldest-first about 377 s with 10 robots. An estimate from the planner's time model plus 4 s per trip, not a bound |
| E7.6 | Where a robot's time goes (10 robots, 3 seeds): turning 56-60 s, refused a cell 16-26 s, no work left 37-53 s of about 420 s |
| E7.7 | 20 robots, 120 jobs, seeds 101-103: proposed 512 s and always finished. Stop-and-wait did not finish within 1800 s in 2 of 3 runs, 603 s in the third |
| E7.8 | Cause of E7.7: opposing streams of robots in the two-lane cross aisle keep rerouting around each other (3,977 reroutes). This is a property of rerouting without knowing the others' plans, not a crash. A better stop-and-wait rule could behave better |

**Phase 8 and 9**

| ID | Result |
|---|---|
| E8.1 | Unstarted jobs of a failed robot are delivered by others. A load on a failed robot is reported as stranded |
| E8.2 | No robot ran empty in a long shift, and robots starting with low batteries charged and finished all jobs |
| E9.1 | Separate robot processes deliver jobs with no gateway running |
| E9.2 | An emergency stop reaches a robot that cannot hear the operator, through the other robots |
| E9.3 | 8 people on random ways among 6 working robots. Before people watched for robots: 4 contacts in 3 runs of 75 s. After: 0 contacts in 16 runs: 12 of 120 s and 4 of 60 s |
| E9.4 | Obstacles placed as close in front of a moving robot as the operator controls accept: no contact |
| E9.5 | After these changes, evaluation trial P, 10 robots, seed 1 is repeated exactly |
| E9.6 | Live dashboard, 4 people, blocked cells and a breakdown, about 500 snapshots: smallest gap robot to rack 14 cm, person to rack 22 cm, person to robot 19 cm |

**Phase 11: central baseline**

| ID | Result |
|---|---|
| E11.1 | B1 during development, 10 robots, seeds 101-105, total: first version 500 s; priorities from the plan 495 s; separate message numbering per robot 462 s; priorities may fall 468 s; no aisle locks 473 s. The fourth version was kept |
| E11.2 | Mutual exclusion still holds when priorities may fall: 300 random protocol runs |
| E11.3 | With the learned policy switched off, the final code repeats an evaluation trial exactly, in every metric |
| E11.4 | Results of all 624 trials |
| E11.5 | Slowest auction-only trial with 10 robots: seed 27, 1191 s and 503 reroutes, the same behaviour as E7.8. Kept in the data |
| E11.6 | A robot that restarts 40 cm from a cell centre got stuck at a corner; two of four start positions failed before the fix, none after |
| E11.7 | After that fix, two evaluation trials (proposed seed 1, stop-and-wait seed 2, 10 robots) gave identical metrics |
| E11.8 | Random operator actions, 6 robots, 240 s: no collision on seeds 501-506 before the fix, nor on 501-510 after it. The fault above did not show up here, so this test alone would have missed it |
| E11.9 | The evaluation stopped saving after 450 trials: in blocked aisles, proposed method, seed 3, a robot stood where a pallet should drop at 40 s, the simulator refused, and that one error ended the run. Now a pallet waits until the spot is clear and nobody is too close to brake, and a failed trial is reported without losing the others. No finished trial was affected |
| E11.10 | With the corrected code four finished trials were repeated exactly, in every metric: proposed 10 robots seed 1, stop-and-wait 5 robots seed 2, central 5 robots seed 3, negotiation only 3 robots seed 4 |

**Phase 12**

| ID | Result |
|---|---|
| E12.1 | 140 tests of the robot software pass with NumPy 1.26.4, PyYAML 6.0.1 and msgpack 1.0.3 |
| E12.2 | The ROS 2 node's own code runs against stand-in ROS modules and stops the wheels when odometry falls silent. Real ROS 2 was not available |
