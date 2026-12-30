# Phase 1: Architecture and Implementation Plan

Edge-AI Based Distributed Fleet Coordination and Autonomous Collision Avoidance for Smart Warehouses

Status: approved 2026-12-30. Numbers here are design parameters or estimates, not measured results.
Values changed during implementation are updated here and listed in `PROJECT_STATUS.md`.

## 0. Design principles

1. **Safety never depends on communication.** Each robot can always stop within the space it can see.
   Communication makes the fleet efficient; it does not make it safe.
2. **The simulator is the world, not a coordinator.** It integrates physics and produces noisy sensor data.
   It never tells a robot what to do, and robots never read ground truth.
3. **One agent codebase, two runtimes.** The same agent runs in a deterministic lockstep runtime (for
   experiments) and as one OS process per robot over real UDP (for demonstration and hardware).
4. **The dashboard is an observer.** Killing it must not change fleet behaviour. This will be an automated test.
5. **Claims come from experiments.** The baselines and metrics are fixed here, before any results exist.

## As built: differences from this plan

This document is the plan from Phase 1. The phase documents describe the finished system. The main differences:

| Planned | Built | Reason |
|---|---|---|
| Separate request and reply messages for right-of-way | Claims inside the periodic state message | Lost packets repair themselves (D4.1) |
| ORCA in open areas | Claims everywhere, ORCA only studied | It got stuck in aisles and in crowds (E6.4) |
| `baselines/` and `analytics/` folders | Settings in `core/methods.py`, `simulation/central.py`, `experiments/` | Baselines share almost all code with the proposed method |
| pandas, PyTorch | Not used | CSV module and NumPy were enough |
| ROS 2 message definitions | Standard messages only | Robots talk over UDP, ROS stays on the robot |
| Live switching of local avoidance | Every switch of method starts a new run | There is only one avoidance method |
| 30 seeds in every cell | 30 nominal, 10 per disturbance, 8 with 20 robots | Simulation time |

## 1. System architecture

<!-- figure: system | Planned system: robots talk directly, the gateway only observes -->
```mermaid
flowchart TB
  subgraph R1[Robot 1 process]
    A1[Agent core] --- H1[HAL]
    A1 --- T1[Transport]
  end
  subgraph R2[Robot 2 process]
    A2[Agent core] --- H2[HAL]
    A2 --- T2[Transport]
  end
  subgraph R3[Robot N process]
    A3[Agent core] --- H3[HAL]
    A3 --- T3[Transport]
  end
  T1 <-->|UDP peer to peer| T2
  T2 <-->|UDP peer to peer| T3
  T1 <-->|UDP peer to peer| T3
  H1 <-->|sensors / wheel commands| W[Simulator: physics, sensors, faults]
  H2 <--> W
  H3 <--> W
  T1 -.telemetry copy.-> G[Gateway: read-only observer]
  T2 -.-> G
  T3 -.-> G
  W -.ground truth for display and metrics.-> G
  G -->|WebSocket| D[React dashboard]
  D -->|scenario commands: faults, obstacles| W
  S[Task source: stations, WMS or dashboard] -->|TASK_ANNOUNCE only| T1
```

The task source announces that work exists. It does not choose who does it.

### 1.1 Inside one robot

<!-- figure: agent-plan | Planned structure of one robot -->
```mermaid
flowchart LR
  HAL[HAL: odometry, pose fixes, range scan, battery] --> LOC[Localization EKF]
  HAL --> PER[Perception and local map]
  NET[Peer table and membership] --> PRED[Trajectory prediction and TTC]
  LOC --> PRED
  PER --> PRED
  TASK[Task manager and auction] --> PLAN[Planner]
  BAT[Battery manager] --> TASK
  PLAN --> NEG[Zone negotiation and deadlock]
  PRED --> NEG
  NEG --> LCA[Local avoidance]
  LCA --> SH[Safety shield]
  SH --> HAL
  NEG --> XAI[Decision log]
  TASK --> XAI
```

| Layer | Rate | Responsibility | Works without network? |
|---|---|---|---|
| Strategic | 1 Hz and on events | Tasks, charging, global route | Yes, on known tasks only |
| Tactical | 5 Hz | Reservations, right-of-way, deadlock | Falls back to sight-based rules |
| Reactive | 20 Hz | Tracking, local avoidance | Yes |
| Safety shield | 20 Hz, last word | Clamp speed to the braking envelope | Yes |

### 1.2 Two runtimes

| | Lockstep | Distributed |
|---|---|---|
| Processes | One | One per robot, plus simulator and gateway |
| Network | Simulated and seeded | Real UDP sockets with injected loss and delay |
| Clock | Virtual, faster than real time where possible | Wall clock |
| Reproducible bit for bit | Yes | No, because the OS schedules it |
| Used for | Experiments, tests, training | Demo, decentralization proof, hardware |

This split is needed because real processes cannot give identical trials for identical seeds. In lockstep mode
agents still share no objects: they exchange only serialized bytes, and a test will enforce this.

## 2. Technology stack

| Area | Choice | Why | Rejected alternative |
|---|---|---|---|
| Agent and simulator | Python 3.12, NumPy | Installed here, and matches ROS2 Jazzy on Ubuntu 24.04 | Python 3.14: no match with that ROS2 release |
| Peer messaging | UDP with MessagePack | Runs on macOS, Linux and Pi with one small dependency | JSON: larger. ROS2 only: cannot run on this Mac today |
| ROS2 | Thin adapter over the same message schema | Keeps the core testable without ROS2 | Building everything on `rclpy` |
| Gateway | FastAPI and WebSocket | Small, typed, async | Flask-SocketIO |
| Dashboard | React, TypeScript, Vite, Tailwind, Recharts | As requested | |
| Map rendering | Canvas | Smooth with 20 robots, trails and a heatmap | SVG: many DOM nodes per frame |
| Config | YAML validated at load | Readable, and bad values fail early | |
| Tests | pytest, Hypothesis | Hypothesis suits protocol invariants | |
| Statistics | pandas, SciPy, Matplotlib | Experiments only, not installed on robots | |
| Learning (optional) | PyTorch to train, NumPy to run | Robots do not need PyTorch | |

## 3. Module breakdown

```
edge-amr-fleet/
├── backend/
│   ├── core/                 types, config, clock, geometry
│   ├── hal/                  RobotDriver interface; simulator driver; hardware template
│   ├── environment/          layout, zones, obstacles, stations
│   ├── simulation/           physics, sensors, fault injection, both runtimes
│   ├── agents/               agent loop, state machine, localization, decision log
│   ├── communication/        codec, UDP and simulated transports, membership, sync
│   ├── planning/             A*, D* Lite, SIPP, reservations, congestion costs
│   ├── collision_avoidance/  prediction, TTC, negotiation, ORCA, safety shield
│   ├── deadlock_detection/   wait-for graph, recovery
│   ├── task_allocation/      bids, claims, leases, reassignment
│   ├── battery_management/   energy model, charging policy
│   ├── baselines/            stop-and-wait, centralized planner
│   ├── learning/             optional RL module
│   ├── analytics/            metrics, CSV export
│   ├── gateway/              observer and WebSocket API
│   └── main.py
├── ros2_ws/                  message definitions and adapter node
├── frontend/  tests/  experiments/  configs/  documentation/  docker/
├── PROJECT_STATUS.md
└── README.md
```

Additions to the suggested layout: `core`, `hal`, `baselines`, `learning`, `gateway` and `ros2_ws`. An import
rule, checked by a test, forbids agent-side modules from importing `simulation`.

**Hardware abstraction.** `RobotDriver` exposes `read_odometry`, `read_pose_fix`, `read_scan`, `read_battery`,
`command_velocity(v, w)` and `emergency_stop`. Moving to hardware means writing one new driver.

**Warehouse model.** 39 m x 24 m with 1 m cells. Racks form one-robot-wide aisles joined by wider cross
aisles, with pickup and drop stations and chargers. Robots are discs of radius 0.35 m with differential drive,
maximum speed 1.5 m/s and braking of 1.0 m/s². Aisles are two-way by default because that creates the head-on
conflicts this project must solve.

**State machine.** The operating states you listed, with two orthogonal flags. `COMMUNICATION_DEGRADED` is
tracked separately from the activity, because a robot can be both `DELIVERING` and degraded. The dashboard shows
the most severe state and the underlying activity.

## 4. Communication protocol

Every packet carries: protocol version, message type, sender ID, boot ID, sequence number, send time and body.
The boot ID distinguishes a restarted robot from old packets.

| Message | Trigger | Purpose |
|---|---|---|
| STATE | 10 Hz | Pose, velocity, uncertainty, battery, status; doubles as heartbeat |
| INTENT | 2 Hz and on replan | Timed path for the next 15 s, destination, what I am waiting for |
| ZONE_REQUEST / REPLY / RELEASE | On approach | Right-of-way for an aisle or intersection |
| TASK_ANNOUNCE / BID / CLAIM / TASK_STATUS | On events | Distributed auction |
| HAZARD | On events | Blocked cell or failed robot, with expiry |
| SYNC_DIGEST / SYNC_DELTA | 1 Hz / on mismatch | Repair missed state after loss or partition |
| ESTOP | On events, repeated | Fleet-wide stop |
| DECISION | On events | Telemetry only; peers ignore it |

**Delivery.** Periodic messages are never retransmitted, because the next one replaces them. Requests, claims and
releases are repeated until acknowledged, and handling them twice has no extra effect.

**Staleness.** Reject a packet if its boot ID or sequence number is old. Age is measured on the receiver's own
clock, plus an estimated transit delay from echoed timestamps. Clocks should be synchronized with chrony, and
reservations carry an error margin.

**Membership.** `ALIVE` until 1 s of silence, then `SUSPECT`, then `LOST` at 3 s. At 10 Hz, `SUSPECT` needs about 10
consecutive losses. With independent 30% loss that is 0.3^10, or about 6 in a million per window. At 50% it is
about 1 in 1,000. Real Wi-Fi loss comes in bursts, so the simulator will include a burst-loss model.

**Load estimate for 20 robots.** Assuming 150-byte STATE and 500-byte INTENT bodies plus 28 bytes of UDP/IP
header, unicast to every peer is about 4,560 packets/s and 8.6 Mbit/s. Wi-Fi multicast reduces packet count but is
sent without acknowledgement at a low rate. Unicast is the default, with multicast for discovery and as an option.

**Security.** The prototype assumes a trusted network. An optional shared-key HMAC rejects forged packets.
Confidentiality is out of scope.

## 5. Algorithms and mathematics

### 5.1 Path planning

| Algorithm | Role | Complexity | Trade-off |
|---|---|---|---|
| A* | Shortest static path; baseline planner | O(E log V) | Ignores other robots |
| D* Lite | Repairs the route when a cell is blocked | Worst case as A*; usually less for local changes | More state and more complex code |
| Windowed SIPP with shared reservations | Cooperative, time-aware planning | O(I log I) for I cell-interval states, plus edges | Depends on priority order, so not optimal or complete |
| ORCA | Smooth avoidance in open areas | O(n) expected per robot for n neighbours | Can deadlock in narrow aisles |

SIPP (Safe Interval Path Planning) is a form of reservation-based Cooperative A*. It searches over
`(cell, free time interval)` instead of `(cell, every timestep)`, which suits robots with real acceleration. The
window is 15 s and is replanned as the robot moves.

**Execution drift.** Real robots run late. Reservations therefore fix the *order* in which robots use a cell. A
robot enters only once its predecessor has left, even if the scheduled time has passed.

**Congestion-aware cost** for zone z with predicted density ρ and capacity C:

    cost = (length / v_max) · (1 + α · (ρ_z / C_z)^β)

ρ combines current occupancy with peers' INTENT messages. A route changes only if the saving exceeds a threshold,
which prevents robots from oscillating between two aisles.

### 5.2 Localization

An extended Kalman filter over (x, y, θ) fuses drifting wheel odometry with intermittent noisy pose fixes, such as
floor markers. Its covariance feeds collision prediction and is shared in STATE.

### 5.3 Collision prediction

For relative position p, relative velocity v and combined radius R, solve |p + v·t| = R:

    a = v·v,  b = p·v,  c = p·p − R²
    TTC = (−b − √(b² − a·c)) / a     if a > 0, b < 0 and b² ≥ a·c; otherwise no collision
                                      (c ≤ 0 means the discs already overlap)

Straight-line TTC gives false alarms at corners, so the robot also steps both *intended* paths over a 5 s horizon.
With predicted distance d(t) and position uncertainty σ(t) along the line between the robots:

    risk = max over t of Φ((R − d(t)) / σ(t))

At each instant this is a conservative bound under the Gaussian model, because it replaces the disc with a
half-plane containing it.

**On the term "AI".** This is probabilistic prediction and planning, not a trained neural network. Present it that
way in a viva. Learning is confined to section 5.8.

### 5.4 Right-of-way negotiation

Aisles and intersections are *zones*. Before entering, robot i computes its cost of giving way:

    y_i = w_i · min(extra time if I wait, extra time if I reroute) + aging · time already waited

The weight w_i reflects deadline, payload and battery urgency. The robot with the **lower** cost yields, using
whichever of waiting or rerouting is cheaper for it. Ties break by ID. Three rules make this sound:

- y_i is frozen when the request is sent, so all robots compare the same numbers.
- A robot already inside a zone always keeps it.
- Aisle grants are directional, so robots may follow each other in the same direction.

Because frozen scores plus IDs form a total order, one zone's requests cannot create circular waiting. Circles can
still form across *several* zones, so section 5.5 is still needed. The exchange follows Ricart-Agrawala mutual
exclusion and costs about 2(N−1) messages per entry before retransmission.

**With a silent peer.** Mutual exclusion cannot be both safe and always available during a network partition. If the
silent peer could physically have reached the zone (last position plus v_max times silence), the robot does not
assume it is clear. It enters only by sight at reduced speed.

### 5.5 Deadlock detection and recovery

Each INTENT says whom the robot is waiting for, so every robot builds its own wait-for graph and finds cycles by
depth-first search in O(V+E). A cycle must persist across several updates before anyone acts, since delayed messages
can show a deadlock that is not there. All members then apply the same rule: the lowest-cost robot with a free
retreat backs out to a passing point and replans. Aging prevents the same robot from always losing.

If two robots meet head-on without communication, the one that has travelled less far into the aisle reverses. Ties
break by compass direction. Both robots can observe these facts, so no message is needed.

### 5.6 Safety shield

Stopping distance with reaction time t_r and braking a:

    d_stop(v) = v·t_r + v² / (2a)

With t_r = 0.15 s, v = 1.5 m/s and a = 1.0 m/s², d_stop = 1.35 m. Two robots head-on need
2·1.35 + 2·0.35 + 0.2 margin = 3.6 m, which is inside the assumed 6 m sensor range. At blind corners the robot limits
its speed so that d_stop fits in half the clear distance it can see. The shield can only slow or stop the robot.

This argument assumes the sensor detects the obstacle, braking performs as modelled, and nothing drives into an
already stopped robot. The simulation will test it, but that is not a safety certification.

### 5.7 Task allocation, energy and recovery

**Auction.** Each robot bids its estimated completion time:

    bid = time to finish current work + travel + service + congestion penalty

A robot may bid only if

    E_now − E_task − E_to_nearest_charger ≥ E_reserve

Bids are broadcast for a short window. Every robot independently picks the lowest (bid, ID), and the winner sends a
CLAIM carrying an epoch number and a 10 s lease that it keeps renewing. If a partition produces two winners, a fixed
merge rule on (progress, epoch, bid, ID) leaves one after reconnection.

**Energy model.** For robot mass m, payload m_L, rolling resistance c_r and drivetrain efficiency η:

    P = P_idle + max(0, (m + m_L)·(c_r·g + a)·v) / η

Charging is linear to 80% and then tapers. Robots reserve chargers through the same lease mechanism.

**Robot failure.** A silent robot and a dead robot look identical over the network. So:

| Situation | Action |
|---|---|
| Task not yet picked up | Reassigned when the lease expires |
| Payload already on the lost robot | Task is marked stranded. Reissued only if source stock allows; otherwise flagged for a person |
| Lost robot's location | Avoided. Marked as a fixed obstacle once a peer sees it stationary |

### 5.8 Optional learning module

Scope: a small policy with shared parameters that adjusts congestion weights and intersection urgency (w_i, α). It
only picks among options the classical planner already considers valid, and the safety shield stays active. It is
trained and tested on separate seeds. If it does not beat the classical policy, the report will say so.

### 5.9 Explainability

Each decision record stores the rule that fired, the actual input values and the rejected alternatives. The sentence
on the dashboard is generated from that record, so the explanation cannot differ from the real reason.

## 6. Evaluation plan (fixed before results)

| Configuration | Coordination | Allocation |
|---|---|---|
| B0 | Stop-and-wait: A*, halt when blocked, fixed-priority timeout | Nearest idle robot |
| B0+ | Stop-and-wait | Auction |
| B1 | Centralized prioritized planner, full information | Central greedy |
| P− | Proposed | Nearest idle robot |
| P | Proposed | Auction |

B0, B0+, P− and P separate the gain from coordination from the gain from allocation. B1 is the *strong* baseline.
With perfect communication it may beat P, and that would be reported. The case for P is that it has no single point
of failure.

- **Fleet sizes:** 3, 5, 10, 20.
- **Scenarios:** nominal, blocked aisle, 10/30/50% loss, partition, robot failure, forced head-on, low battery. B1 is
  also tested with coordinator failure.
- **Trials:** 30 paired seeds per cell, with identical layout, starts, tasks and faults.
- **Statistics:** paired difference with 95% bootstrap interval, plus Wilcoxon signed-rank test. Trials that do not
  finish are reported, never dropped.
- **Collision:** footprints overlap in ground truth. **Near miss:** clearance below 0.2 m while closing.
- **Primary target:** P at least 20% faster than B0 in total completion time.

**Expectation.** With 3 robots there may be too little traffic for coordination alone to give 20%. Gains should grow
with congestion. If the target is missed at some fleet size, the result stands as measured.

## 7. Development roadmap

Times are rough estimates of my own working time, including test runs. They exclude your review time, hardware work
and the full experiment batch, whose run time can only be estimated after simulator speed is measured in Phase 2.

| Phase | Output | Exit test | Estimate |
|---|---|---|---|
| 2 Environment and simulator | Layout, physics, sensors, fault hooks | Same seed gives same trace; no teleporting; speed measured | 5-10 min |
| 3 Robot agents | HAL, EKF, state machine, tracking, shield | 3 robots drive routes; no simulator imports in agents | 5-10 min |
| 4 Communication | Codec, transports, membership, sync | 3 processes exchange UDP; stale packets rejected | 5-10 min |
| 5 Planning | A*, D* Lite, SIPP, **B0 baseline** | D* Lite cost equals A*; reservations never overlap | 10-15 min |
| 6 Avoidance and deadlock | TTC, zones, ORCA, wait-for graph | Zero collisions in stress seeds; forced deadlocks clear | 15-30 min |
| 7 Allocation | Auction, leases, congestion routing | One owner per task after a partition heals | 5-10 min |
| 8 Battery and recovery | Energy, charging, failure handling | Kill a robot mid-task; work is reassigned | 5-10 min |
| 9 Dashboard | Gateway and React UI | Fleet unaffected when the gateway is killed | 10-20 min |
| 10 Integration | Full distributed demo | All scenario controls work end to end | 10-15 min |
| 11 Experiments | B1, runner, CSV, charts, optional RL | Every chart regenerates from CSV | 15-30 min plus batch |
| 12 Finish | Full documentation, ROS2 adapter, deployment guide | Clean install follows the README | 10-20 min |

Phase 6 is the least certain. One change from your order: the B0 baseline moves from Phase 11 to Phase 5, so that
later features can be checked against it as they are built.

Each phase ends with passing tests, run instructions and an updated `PROJECT_STATUS.md`.

## 8. Requirements

**This machine (checked 2026-12-30):** Apple Silicon Mac, 8 cores, 8 GB RAM, 67 GB free, Python 3.12.5.

| Needed | Status | From phase |
|---|---|---|
| Python 3.12 | Installed | 2 |
| Node.js LTS | **Missing** | 9 |
| Docker, or a Linux machine | **Missing** | 12, to test the ROS2 adapter and containers |
| ROS2 Jazzy | **Missing** | 12, inside Docker or Linux |

**Robots, later:**

| Part | Recommendation |
|---|---|
| Computer | Raspberry Pi 5 or Pi 4 (4 GB or more) with Ubuntu 24.04 and ROS2 Jazzy |
| Jetson | Original Jetson Nano is limited to JetPack 4 (Ubuntu 18.04), so it needs containers. Orin Nano is a better choice, with JetPack 7.2 (Ubuntu 24.04) no container is needed |
| Sensors | 2D lidar, wheel encoders, IMU, floor-marker camera |
| Safety | Hardware emergency-stop circuit independent of this software |
| Network | 5 GHz access point on a local LAN; no internet needed |

## 9. Risks and mitigation

| Risk | Effect | Mitigation |
|---|---|---|
| Hidden centralization through the simulator | Core claim fails under questioning | Separate processes, import rule, bytes-only exchange, kill-the-gateway test |
| 20% target not met | A success criterion fails | Separate coordination and allocation gains; report by fleet size |
| Weak baseline accusation | Results dismissed | B1 strong baseline; rules fixed here in advance |
| Robots disagree under packet loss | Conflicting right-of-way | Repeated requests, sight-only entry, independent shield |
| ORCA assumes free sideways motion | Poor tracking on differential drive | Enlarged radius, open areas only, shield underneath |
| Livelock or repeated rerouting | Robots move but finish nothing | Aging, frozen scores, change threshold, progress watchdog |
| False deadlock or false failure detection | Wasted moves, duplicated work | Persistence check, leases, merge rule |
| Python too slow at 20 robots | Missed control deadlines | Measure per-tick time from Phase 3; optimize only what profiling shows |
| 8 GB RAM with 20 processes and a browser | Slow demo | Demo with 3-10 processes; use lockstep mode for 20 |
| ROS2 adapter untested on this Mac | Unverified claim | Mark it unverified until run on Linux or Docker |
| Simulation differs from hardware | Overclaimed results | Label all results as simulation; staged bring-up guide |

## 10. Limits of what will be claimed

- Results are simulation results. No physical robot is controlled.
- Emergency stop is a software feature, not a certified safety function. Real sites need compliance work such as
  ISO 3691-4.
- The planner is not globally optimal, and distributed prioritized planning has no completeness guarantee.
- Changing local avoidance can happen live. Switching between baseline and proposed coordination restarts the
  scenario, because their reservation states are incompatible.
