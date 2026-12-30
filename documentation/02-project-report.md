# Project Report

**Edge-AI Based Distributed Fleet Coordination and Autonomous Collision Avoidance for Smart Warehouses**

All results are from simulation. No physical robot was used.

## 1. Abstract

Warehouse robots usually depend on a central fleet manager. In this project every robot plans, negotiates right-of-way and bids
for jobs on its own computer, over an unreliable radio. A safety shield that needs no messages lets it stop in time. The system
runs as separate programs with a live 3D dashboard that only observes. People can walk through the hall, and the hall itself can be
changed by a few settings. The method is compared in simulation with stop-and-wait traffic
rules and with a central planner, on identical seeds.

<!-- latex: sections/abstract-results -->
Results: see the [result tables](results/tables.md) or the [PDF report](latex/report.pdf).
<!-- /latex -->

## 2. Problem statement

Several mobile robots share narrow warehouse aisles. They must deliver jobs quickly without touching racks, people or each
other. They must also keep going when the network is poor, an aisle is blocked, a robot fails, or batteries run low. The task
is to do this **without a central controller**, on computers small enough to ride on the robots, and to measure honestly
whether it beats a simple stop-and-wait method.

## 3. Limits of existing approaches

| Approach | Strength | Limit |
|---|---|---|
| Central fleet manager | Sees everything | Single point of failure; robots depend on constant contact with it |
| Stop-and-wait traffic rules | Simple | Robots block each other; no planning ahead |
| Reactive avoidance such as ORCA | Fast, little communication | No notion of who gives way. In our study it got stuck in a 1 m aisle |
| Optimal multi-robot path finding | Best routes | Computing time grows quickly with fleet size; assumes exact execution |

## 4. Proposed system

Every robot runs the same program and decides for itself:

1. It tells its neighbours where it is, what it has claimed and where it will be in the next 15 s.
2. It plans a route that avoids others *in time*, not only in space.
3. It asks for each cell or aisle before entering. The robot that would lose more by waiting goes first.
4. It bids for jobs with its expected delivery time.
5. A safety shield, which needs no messages, limits speed so that the robot can always stop.

## 5. Architecture

Robots are separate programs that talk over UDP. The dashboard only listens. The simulated warehouse replaces the robot
bodies and can be swapped for real drivers. Details: [architecture](01-architecture.md).

## 6. Block diagram

<!-- figure: robot | Software of one robot -->
```mermaid
flowchart LR
  subgraph Robot [Each robot]
    S[Sensors] --> L[Position estimate]
    S --> O[Obstacle detection]
    L --> N[Route planning and right-of-way]
    O --> N
    M[Jobs, battery, charging] --> N
    N --> T[Path tracking] --> SH[Safety shield] --> W[Wheels]
    O --> SH
    C[Radio] <--> N
    C <--> M
  end
  C <-->|UDP| P[Other robots]
  C -.->|copy| G[Gateway] --> D[Dashboard]
  J[Job source] -->|announces jobs| C
```

## 7. Data flow

<!-- figure: dataflow | What a robot receives and sends -->
```mermaid
flowchart TB
  F[Sensor frame, 20 Hz] --> A[Robot agent step]
  I[Received packets] --> CH[Check format, key, age, order] --> A
  A --> CMD[Speed command]
  A --> ST[STATE, 10 Hz: pose, claims, acknowledgements]
  A --> IN[INTENT, 2 Hz: timed path for 15 s]
  A --> TK[TASKS, 2 Hz: job records and bids]
  A --> HZ[HAZARD: blocked cells]
  A --> RP[REPORT: decisions, for observers only]
```

## 8. Algorithms

This is the overview. [How the algorithms work](03-algorithms.md) explains each one step by step with worked examples.

| Algorithm | Used for | Idea |
|---|---|---|
| A* | Baseline routes | Shortest path with a distance estimate |
| D* Lite | Distances to the goal when cells get blocked | Repairs the old search instead of starting again |
| SIPP | Main route planner | Searches over *free time intervals* of each cell, so waiting is part of the plan |
| Claims after Ricart and Agrawala | Right-of-way | Enter only after every neighbour has seen the claim and does not object |
| Wait-for graph | Deadlock detection | A circle of robots waiting for each other is a deadlock |
| Auction with record merging | Job allocation | Lowest expected delivery time wins; a fixed rule settles conflicts |
| Extended Kalman filter with lidar matching | Position | Combines wheels, floor markers and rack edges |
| ORCA | Studied, not used | See section 11 |
| Cross-entropy method | Optional learned priorities | Tries weights, keeps the best quarter, repeats |

**Is this AI?** It is planning, prediction under uncertainty and multi-agent negotiation, which are classical AI. It is not a
neural network. The only learned part is the optional policy in section 15.

## 9. Mathematical models

| Model | Formula |
|---|---|
| Motion | x' = v cos θ, y' = v sin θ, θ' = ω, with limits on speed and acceleration |
| Stopping distance | d = v·t_r + v²/(2a) |
| Time to collision | TTC = (−b − √(b² − ac))/a with a = v·v, b = p·v, c = p·p − R² |
| Collision risk | max over t of Φ((R − d(t))/σ(t)), a conservative bound |
| Priority | score = 10 · (5 · urgency + waiting time + detour, at most 30 s) |
| Crowding | factor = 1 + (users/capacity)² |
| Bid | time until free + empty trip + loaded trip + service + crowding |
| Energy | P = P_idle + (m + m_L)(c_r g + a)v/η |
| Job accepted if | E_now − E_jobs − E_to_charger ≥ 12% |
| Burst loss | Two states, P(end) = 1/L, P(start) = p/(L(1 − p)) |

p and v in the time to collision are relative position and speed, R is the sum of the radii, σ the position uncertainty.

## 10. Communication protocol

Packets are MessagePack over UDP, at most 1,400 bytes: `[version, type, sender, boot, sequence, sent_at, body]`, with an optional
key check. A packet is ignored if it is malformed, out of order, from before a restart, or more than 0.5 s late. Nothing is
retransmitted, because the next message repeats the full state. A silent robot is SUSPECT after 1 s and LOST after 3 s.

## 11. Collision avoidance logic

| Layer | Works without messages? |
|---|---|
| 1. Plan around announced paths | No |
| 2. Claim cells and aisles before entering | No |
| 3. Shield: never drive faster than the free distance allows | Yes |

ORCA was implemented and tested. It worked on an open floor with up to 8 robots, but robots in a 1 m aisle and in a circle of
12 never arrived.

**People in the hall.** People walk around racks, obstacles, robots and each other. They wait for robots and go another way when they
are stuck. They never step into the stretch a moving robot needs to stop. The robots rely on that: with people who noticed robots
only at half a metre, 4 contacts happened in 3 short runs, and with watchful people none happened in 16 runs of 60 to 120 s (E9.3).

## 12. Task allocation

Each robot bids for jobs it has the energy for and claims one only if it hears no lower bid. If two robots claim the same job
while out of contact, the merge rule picks one when they meet. Jobs of a silent robot are offered again after 10 s. A load on a
failed robot is reported as stranded, because no software can move it.

## 13. Deadlock recovery

Robots publish whom they are waiting for. If a robot finds itself in a circle for 1 s, all members pick the same victim, the one
with the weakest claim. It backs away to a free cell in a wide lane, waits 3 s and tries again. This is a good rule, not a
proof that every deadlock is resolved.

## 14. Experimental setup

| Item | Value |
|---|---|
| Map | 39 × 24 m, 22 aisles of 1 m, each one robot wide, two-lane cross aisles. Eight other layouts were tried with one run each |
| Robots | 3, 5, 10 and 20; radius 0.35 m; 1.5 m/s |
| Jobs | 6 per robot, same for every method |
| Radio | 1% loss and random delay, unless stated otherwise |
| Methods | Proposed; stop-and-wait; each of the two halves of the proposal alone; central planner |
| Pairing | Same map, starts, jobs, faults and seed for every method |
| Seeds | Evaluation 1 to 30; tuning from 101. Never mixed |

A trial that needs more than 1,200 simulated seconds counts as not finished and enters with 1,200 s. Disturbances have 10 seeds and
20 robots have 8, because of the simulation time. The evaluation runs frozen copies of the code: one for the first 450
trials and a corrected one for the rest (E11.9). Repeated trials gave identical numbers with both. The corrections of
the final review came later and change only trials with a radio split.

## 15. Performance evaluation

<!-- latex: sections/results -->
See the [result tables](results/tables.md), the
[charts](results/), the [PDF report](latex/report.pdf) or the [paper](latex/paper.pdf). `documentation/latex/build.sh` refreshes
them all.
<!-- /latex -->

## 16. Limitations

- **Simulation only.** Sensors, wheels, radio and people are models. Real robots are likely to do worse.
- The goal of 20% less time than stop-and-wait was not reached with 3, 5 or 10 robots, only with 20. Section 15 says what was measured.
- A broken robot that nobody removes can keep the fleet from finishing: 5 of 10 runs. In two of them other robots blocked each other near it.
- The radio split revealed a fault that was corrected after the evaluation. The original trials stay in the tables (E12.R2).
- Actions of the operator, such as repairing a robot, are covered by tests and a random stress test, not by the main evaluation. One
  fault was found there and corrected (phase 6 document, section 9).
- Safety rests on assumptions: brakes work as modelled, lidar sees the obstacle, nothing drives into a stopped robot, and
  people do not step out right in front of a moving one. Robots do not slow down at blind corners. Mutual
  exclusion of cells holds only between robots in contact.
- The settings of the proposed method were tuned with some effort on separate seeds. The baselines got less attention.
- The methods were compared on one map. In other layouts the fleet was only shown to work.
- Traffic grows with the square of the fleet size, since every robot informs every other.
- ROS 2 adapter, Docker files and hardware guide are untested. The dashboard has no login.

## 17. Future scope

Tests on three real robots; comparisons on several maps; slower driving past blind corners; messages only to nearby robots; a stronger central planner for comparison; jobs that
arrive during the day; people predicted instead of only seen; a safety assessment.

## 18. Hardware deployment

See the [deployment guide](hardware-deployment.md): choice of computer, network, ROS 2, and bring-up in seven stages.

## Likely viva questions

| Question | Short answer |
|---|---|
| Where is the central server? | There is none. A test runs the fleet with the dashboard switched off |
| Isn't the simulator a hidden server? | It plays the physical world. Robots get only sensor readings from it, and robot messages do not pass through it in distributed mode |
| What if two robots claim the same cell at once? | Each needs the other's acknowledgement, which also carries the other's claim. The higher score wins, ties go to the first ID |
| What if the acknowledgement is lost? | The robot waits. The next message, 0.1 s later, repeats it |
| What if the network fails completely? | Robots slow to 0.5 m/s and drive on sight. The shield still works |
| Can a robot starve? | Waiting raises its score all the time |
| Why not ORCA? | It does not decide who gives way. We tested it and it got stuck in aisles |
| Why UDP and not TCP? | Old positions are useless. A fresh message is better than a repeated one |
| Is it optimal? | No. It is a greedy, distributed method |
| Why is there no neural network? | None was needed. The optional learned part has seven weights |
| How do you know it is not a lucky run? | Paired seeds, 95% intervals and a Wilcoxon test. Settings were chosen on other seeds |
| Do people walk through racks? | No. They find a way around, and the simulator stops anything that would enter a rack |
| What if a person jumps in front of a robot? | Inside the braking distance (1.35 m at full speed) nothing can help. The simulation assumes that people look out |
| Does it work in another hall? | Nine layouts were tried. The comparison with the other methods used one |
| Is it safe for people? | Not certified. A real system needs safety-rated sensors and stops |
