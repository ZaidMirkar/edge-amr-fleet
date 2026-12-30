# Evidence Log

Measured results and design decisions, recorded as they happen. This is the source for the research paper: a number may
appear there only if it is listed here or in an experiment CSV.

## Phase 2: simulator (2026-12-30)

Machine: Apple Silicon Mac, 8 cores, 8 GB RAM, Python 3.12.5, NumPy 2.6.0.

| ID | Result | Reproduce with |
|---|---|---|
| E2.1 | Two runs with the same seed are bit-identical | `pytest tests/test_simulation.py -k bit_identical` |
| E2.2 | Stopping distance from 1.5 m/s is within 2 cm of v²/2a = 1.125 m | `pytest -k stopping_distance` |
| E2.3 | Demo digest at seed 1 starts `c04b3af1c47c4721` | `python -m backend.main demo` |
| E2.4 | Speed without agents, in simulated seconds per real second: 256 (3 robots), 181 (5), 106 (10), 57 (20) | `python -m backend.main bench --seconds 15` |

E2.4 is one benchmark invocation, best of three runs per fleet size. It varies between invocations and excludes agent
computing time, so it is not an estimate of experiment speed. Digests may differ on another platform or NumPy version.

## Phase 3: onboard software (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E3.1 | Localization error over 40 seeds (51,776 samples, 65 s route each): RMS 0.0049 m, 95th percentile 0.0101 m, max 0.0363 m; 0 rack collisions | `python -m experiments.localization_accuracy` |
| E3.2 | Before lidar map matching, 3 of 12 seeds stopped short of a narrow entrance and never finished, with lateral error up to 0.12 m. After: 12 of 12 finished | Historical; matching can be disabled by removing the `match_scan` call |
| E3.3 | The shield alone, with no messages, prevented a collision with an unseen pallet, a head-on robot and a crossing person | `pytest tests/test_agent.py -k shield` |

## Phase 4: communication (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E4.1 | Three robot processes noticed a killed peer and a full partition, and recovered after it healed | `pytest tests/test_distributed.py` |
| E4.2 | Loopback UDP round trip between processes, 150 bytes: median 29 us, 99th percentile 135 us, 0 of 3,000 lost. Says nothing about Wi-Fi | `python -m experiments.udp_latency` |
| E4.3 | 3 robot processes for 8 s in real time: 0 of 160 control ticks late | `python -m backend.main distributed --robots 3 --seconds 8` |

## Phase 5: planning (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E5.1 | A* cost equals uniform-cost search; D* Lite distances equal breadth-first search after 300 random map changes; SIPP arrival times equal brute-force time-step search | `pytest tests/test_planning.py` |
| E5.2 | Measured travel time over 200 drives: 0.672 s per cell + 2.670 s per corner + 1.649 s fixed; fit error RMS 0.170 s | `python -m experiments.motion_times` |
| E5.3 | Median computing time: A* 0.18 ms, D* Lite 0.46 ms for a new goal and 0.17 ms for a repair, SIPP with 19 peers 0.40 ms | `python -m experiments.planner_speed` |
| E5.4 | D* Lite repair expanded 9 cells against 40 for a new search (medians) | same |
| E5.5 | On an unobstructed map, guiding SIPP with D* Lite did **not** reduce its search (52 expansions either way) and was slightly slower (0.40 against 0.31 ms) | same |

## Phase 6: right-of-way and deadlock (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E6.1 | No cell ever had two holders in 150 random protocol runs with 2 to 5 robots and up to 70% packet loss | `pytest tests/test_right_of_way.py` |
| E6.2 | Random-destination traffic, 2 seeds of 80 s per condition, visits completed: 20 robots 77 against 64 for stop-and-wait; 10 robots 50 against 49. Too few trials for a claim about size; Phase 11 does that | `python -m experiments.stress --seconds 80` |
| E6.3 | 0 robot and 0 rack collisions in all ten conditions of E6.2, including 50% burst loss, a 60 s partition, a disabled radio and a dead robot | same |
| E6.4 | ORCA alone: all arrived for 2, 4 and 8 robots on an open floor; none within 60 s for 12 robots or for 2 robots head-on in a 1 m aisle | `python -m experiments.orca_study` |
| E6.5 | 20 robots, 3 seeds of 60 s, share of robot time spent waiting for others: about 10% proposed, about 19% stop-and-wait (before the last fixes) | Historical diagnostic script |

## Phase 7: allocation and tuning (2026-12-30)

All on tuning seeds from 101, never on evaluation seeds. 6 jobs per robot. "Total" is the time until the last delivery.

| ID | Result | Reproduce with |
|---|---|---|
| E7.1 | 10 robots, seeds 101-106: total 409 s proposed, 460 s stop-and-wait; mean per job 205 and 238 s. Measured before the bay rule | `python -m experiments.tune --baseline` |
| E7.2 | Bay rule, same seeds: total 412 s, deadlocks 34 instead of 48. Kept for fewer deadlocks, not for speed | same, variant "old bays" |
| E7.3 | 10 robots, seeds 101-105, no variant clearly better: as configured 422 s; switch gain 1 s 426 s; keep-right penalty 0.1 426 s; stronger crowding in bids 421 s. Defaults kept | `python -m experiments.tune --seeds 5` |
| E7.4 | Looking 4 cells ahead 419 s against 412 s on seeds 101-106: no better | same |
| E7.5 | Without any traffic, the auction would need about 335 s and oldest-first about 377 s with 10 robots. An estimate from the planner's time model plus 4 s per trip, not a bound | `python -m experiments.ideal` |
| E7.6 | Where a robot's time goes (10 robots, 3 seeds): turning 56-60 s, refused a cell 16-26 s, no work left 37-53 s of about 420 s | Historical diagnostic script |
| E7.7 | 20 robots, 120 jobs, seeds 101-103: proposed 512 s and always finished. Stop-and-wait did not finish within 1800 s in 2 of 3 runs, 603 s in the third | `experiments.trial` |
| E7.8 | Cause of E7.7: opposing streams of robots in the two-lane cross aisle keep rerouting around each other (3,977 reroutes). This is a property of rerouting without knowing the others' plans, not a crash. A better stop-and-wait rule could behave better | Historical diagnostic script |

## Phase 8 and 9 (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E8.1 | Unstarted jobs of a failed robot are delivered by others. A load on a failed robot is reported as stranded | `pytest tests/test_tasks.py -k failed` |
| E8.2 | No robot ran empty in a long shift, and robots starting with low batteries charged and finished all jobs | `pytest tests/test_tasks.py -k "empty or batteries"` |
| E9.1 | Separate robot processes deliver jobs with no gateway running | `pytest tests/test_operator.py -k without_the_gateway` |
| E9.2 | An emergency stop reaches a robot that cannot hear the operator, through the other robots | `pytest tests/test_operator.py -k cannot_hear` |
| E9.3 | 8 people on random ways among 6 working robots. Before people watched for robots: 4 contacts in 3 runs of 75 s. After: 0 contacts in 16 runs: 12 of 120 s and 4 of 60 s | `pytest tests/test_people.py` repeats the kind of run |
| E9.4 | Obstacles placed as close in front of a moving robot as the operator controls accept: no contact | `pytest tests/test_operator.py -k braking` |
| E9.5 | After these changes, evaluation trial P, 10 robots, seed 1 is repeated exactly | Repeat the trial and compare with `trials.csv` |
| E9.6 | Live dashboard, 4 people, blocked cells and a breakdown, about 500 snapshots: smallest gap robot to rack 14 cm, person to rack 22 cm, person to robot 19 cm | Checked in the browser by a script |

## Phase 11: central baseline (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E11.1 | B1 during development, 10 robots, seeds 101-105, total: first version 500 s; priorities from the plan 495 s; separate message numbering per robot 462 s; priorities may fall 468 s; no aisle locks 473 s. The fourth version was kept | Historical |
| E11.2 | Mutual exclusion still holds when priorities may fall: 300 random protocol runs | `pytest tests/test_right_of_way.py` |
| E11.3 | With the learned policy switched off, the final code repeats an evaluation trial exactly, in every metric | Trial P, 10 robots, seed 1 |
| E11.4 | Results of all 624 trials | `python -m experiments.analyze`, `documentation/results/` |
| E11.5 | Slowest auction-only trial with 10 robots: seed 27, 1191 s and 503 reroutes, the same behaviour as E7.8. Kept in the data | `trials.csv` |
| E11.6 | A robot that restarts 40 cm from a cell centre got stuck at a corner; two of four start positions failed before the fix, none after | `pytest tests/test_coordination.py -k restarts` |
| E11.7 | After that fix, two evaluation trials (proposed seed 1, stop-and-wait seed 2, 10 robots) gave identical metrics | Repeat the trial and compare with `trials.csv` |
| E11.8 | Random operator actions, 6 robots, 240 s: no collision on seeds 501-506 before the fix, nor on 501-510 after it. The fault above did not show up here, so this test alone would have missed it | `python -m experiments.operator_stress` |
| E11.9 | The evaluation stopped saving after 450 trials: in blocked aisles, proposed method, seed 3, a robot stood where a pallet should drop at 40 s, the simulator refused, and that one error ended the run. Now a pallet waits until the spot is clear and nobody is too close to brake, and a failed trial is reported without losing the others. No finished trial was affected | `pytest tests/test_simulation.py -k pallet` |
| E11.10 | With the corrected code four finished trials were repeated exactly, in every metric: proposed 10 robots seed 1, stop-and-wait 5 robots seed 2, central 5 robots seed 3, negotiation only 3 robots seed 4 | Repeat the trial and compare with `trials.csv` |

## Phase 12 (2026-12-30)

| ID | Result | Reproduce with |
|---|---|---|
| E12.1 | 140 tests of the robot software pass with NumPy 1.26.4, PyYAML 6.0.1 and msgpack 1.0.3 | Separate environment with these versions |
| E12.2 | The ROS 2 node's own code runs against stand-in ROS modules and stops the wheels when odometry falls silent. Real ROS 2 was not available | `pytest tests/test_ros_convert.py` |
| E12.R1 | Code review by area after the evaluation had started. About 40 faults found and fixed, most of them in the handling of wrong messages, restarts, start-up and the dashboard. Each serious one has a test | `git log`, `./check.sh` |
| E12.R2 | **Found by the evaluation itself:** after a 60 s radio split, two robots could both hold a cell and neither gave it back. Proposed method, 10 robots, first 8 partition seeds: 4 affected (seeds 2, 4, 7, 8), for 481, 21658, 109 and 43 control steps. No contact, but seed 4 never finished. With `ClaimBook.settle` the same four trials have 0, 2, 1 and 0 steps, and seed 4 finishes after 452 s | `trials.csv` (code before the fix); `pytest tests/test_right_of_way.py -k split` |
| E12.R4 | Radio split repeated with the corrected code, both methods, seeds 1-10: 10.4% less time than stop-and-wait (95% interval 5.6 to 15.3, p = 0.006), all runs finished, no contact. Before the fix: -3.2% (-39.0 to 17.3), one unfinished. Cells held twice: 3 control steps instead of 22,291 | `python -m experiments.evaluate --only partition --out FILE`, `partition-fixed.csv` |
| E12.R5 | Why 5 of 10 runs with a broken robot do not finish: in seeds 5, 9 and 10 it stands on the pickup or drop cell of the last job; in seeds 3 and 8 other robots block each other near it. Not solved | Replay of the five trials to 620 s |
| E12.R6 | Learned policy on seeds 401-420: 0.8% less time (-1.6 to 3.1, p = 0.64). No measurable gain | `learning-test.csv` |
| E12.R3 | The fixes do not change a trial without radio split: proposed 10 robots seed 1 and central 5 robots seed 3 repeat exactly | Repeat the trial and compare with `trials.csv` |

## Decisions

| ID | Decision | Reason |
|---|---|---|
| D2.1 | Robot radius 0.35 m, not 0.40 m | 0.40 m left only 10 cm each side in a 1 m aisle |
| D2.2 | Near-miss threshold 0.2 m, not 0.3 m | Normal passing in a two-lane aisle leaves exactly 0.3 m and would be miscounted. Changed before any coordination result existed |
| D2.3 | Physics at 40 Hz | Divides evenly by the control and lidar rates |
| D2.4 | 60 Wh battery | Makes charging matter in short runs. Absolute energy figures must not be compared with real robots |
| D3.1 | Lidar map matching added to the filter | Markers alone were not accurate enough for 1 m gaps (E3.2) |
| D3.2 | Beam noise set to 6 cm in the filter although the sensor has 2 cm | Neighbouring beams share pose error, so treating them as independent would make the filter overconfident |
| D3.3 | Agents are driven by sensor frames, not by their own timer | The same code then runs in lockstep, in real time and paused |
| D4.1 | Right-of-way claims travel inside the periodic STATE message instead of separate REQUEST, REPLY and RELEASE messages | Every packet repeats the full claim state, so a lost packet is repaired by the next one without retransmission logic |
| D4.2 | Delay measured relative to each peer's fastest packet | Needs no clock synchronization |
| D5.1 | Planner times set from E5.2: 0.67 s per cell, 2.7 s per corner | Reservations are useless if arrival times are wrong |
| D5.2 | Soft keep-right rule for all algorithms, baselines included | Avoids head-on traffic, as real warehouses do. Shared, so it favours no method |
| D5.3 | D* Lite kept although E5.5 shows no gain on a clear map | It supplies exact distances around blockages and detects unreachable goals cheaply |
| D5.4 | The B0 baseline is completed in Phase 6, not 5 | It needs the same cell locks as the proposed method |
| D6.1 | Cell claims instead of ORCA for the fleet | E6.4 |
| D6.2 | Claims after a refused one are withdrawn | Otherwise a waiting robot blocks the one it waits for |
| D6.3 | Head-on without communication is solved by treating the other robot as a blockage, not by the "less far into the aisle" rule planned in Phase 1 | The simpler rule already resolves it in tests |
| D6.4 | Isolation means every peer is LOST (3 s), not merely SUSPECT | Short bursts of loss should not slow the fleet |
| D7.1 | Jobs are records merged by a fixed rule, not a list owned by somebody | Works through partitions without a leader |
| D7.2 | Robots bid their delivery time but choose by empty distance, age and lateness | Bidding decides who is best for a job; the rank decides which job a robot wants |
| D7.3 | Long jobs first was rejected | It gained only about 1% |
| D7.4 | A cell inside the braking distance is never released | Releasing it once led to two holders, a collision and a jam (seed 103, without congestion terms) |
| D8.1 | A load on a failed robot is stranded, not reassigned | Software cannot move it |
| D9.1 | Gateway and simulated warehouse are separate programs | Shows that the dashboard is not needed |
| D9.2 | Operator rules are spread by the robots | They reach robots the operator's radio cannot |
| D9.3 | Delay baseline from the last 10 to 20 s | One very fast early packet, or slow clock drift, otherwise makes all later packets look late |
| D11.1 | B1 uses the same claims and shield as the proposed method | Isolates who decides. It also means B1 is not the best possible central system |
| D11.2 | Fewer seeds for disturbances (10) and 20 robots (8) than the planned 30 | Simulation time. Recorded before the results were complete |
| D11.3 | A trial that has not finished after 1200 s counts as 1200 s | It is never dropped, and the number is always shown |
| D11.4 | The learned policy is found by the cross-entropy method over 7 weights | Seven numbers do not need a neural network, and the result can be explained |
| D11.5 | The fix of E11.6 was added during the evaluation, which runs a frozen copy of the code | No evaluation scenario restarts a robot, and E11.7 shows no difference |
| D9.4 | 3D view with three.js; all surfaces drawn by code | Works without internet, no image licences |
| D12.1 | NumPy requirement lowered from 2.0 to 1.26 | So that ROS 2 and this project can share the system's NumPy |
| D12.R1 | A cell held twice is given back by the robot that is not in it; if neither is, by the weaker claim | Both robots see the same claims, so exactly one gives way. Never applied to a cell inside the braking distance (D7.4) |
