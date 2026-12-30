<div align="center">

# Edge AMR Fleet

### Warehouse robots that coordinate directly with each other. No central server, no cloud.

[![check](https://github.com/ZaidMirkar/edge-amr-fleet/actions/workflows/check.yml/badge.svg)](https://github.com/ZaidMirkar/edge-amr-fleet/actions/workflows/check.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![React and three.js](https://img.shields.io/badge/Dashboard-React_+_three.js-20232A?logo=react)
![Windows, macOS, Linux](https://img.shields.io/badge/Runs_on-Windows_|_macOS_|_Linux-4c566a)
![Status: simulation](https://img.shields.io/badge/Status-simulation-orange)

**[Quick start](#quick-start)** · **[Video](#the-story-in-3-minutes)** · **[Dashboard](#the-dashboard)** · **[How it works](#how-it-works)** · **[Results](#results)** ·
**[Paper](documentation/latex/paper.pdf)** · **[Full report](documentation/latex/report.pdf)**

<img src="documentation/images/dashboard-3d-overview.png" alt="3D dashboard: six robots deliver goods in a warehouse with eleven aisles" width="100%">

</div>

## In short

A warehouse needs many robots to share narrow aisles without crashing or blocking each other. Usually one central computer directs them,
and everything stops if it fails. Here **every robot thinks for itself**: it plans its route, agrees on right of way with its neighbours,
bids for jobs and avoids collisions, all on its own computer. The dashboard only watches. Close it and the robots carry on.

| | |
|---|---|
| **0 contacts** | between robots or with racks, in 667 robot-hours of simulated evaluation |
| **5 to 9% faster** | than stop-and-wait robots with 3 to 10 robots. The goal of 20% was missed there, and passed with 20 robots (52%, 8 runs) |
| **1 program per robot** | talking directly to the others over UDP, without a broker or a leader |
| **9 warehouses** | ready to try, and your own in a few lines |

> [!NOTE]
> **This is a simulation project.** All results come from simulated robots. The parts for real hardware (ROS 2 adapter, Docker files,
> deployment guide) are written but have not been run on hardware.

## The story in 3 minutes

https://github.com/user-attachments/assets/073faace-f791-4e16-bde0-d2004a5ac987

**[Watch it in full quality](documentation/video/the-night-shift.mp4)** (33 MB; press *View raw* or the download button)

*The Night Shift*: one uncut run with six robots. Each scene shows an algorithm at work, with the file that contains it.

| Scene | Algorithm | What it decides |
|---|---|---|
| 0:27 | **Extended Kalman filter** · [`localization.py`](backend/agents/localization.py) | Where am I? |
| 0:47 | **Decentralized auction** · [`auction.py`](backend/task_allocation/auction.py) | Who takes the job? |
| 1:07 | **D\* Lite and SIPP** · [`dstar_lite.py`](backend/planning/dstar_lite.py), [`sipp.py`](backend/planning/sipp.py) | Which way, and when? |
| 1:32 | **Right-of-way claims** after Ricart and Agrawala · [`right_of_way.py`](backend/collision_avoidance/right_of_way.py) | Who goes first? |
| 1:55 | **Wait-for graph** · [`wait_graph.py`](backend/deadlock_detection/wait_graph.py), **safety shield** · [`shield.py`](backend/collision_avoidance/shield.py) | Who backs away? Can I still stop? |
| 2:14 | **Heartbeats and shared job records** · [`peers.py`](backend/communication/peers.py), [`tasks.py`](backend/task_allocation/tasks.py) | Who is gone, and who takes over? |

[Narration, subtitles and how it was made](documentation/video/README.md) · [All algorithms step by step](documentation/03-algorithms.md)

## Quick start

You need Python 3.12 or newer and, for the dashboard, Node.js 20.19+ or 22.12+.

| | macOS, Linux | Windows |
|---|---|---|
| **1. Install**, into this folder only | `./setup.sh` | `setup.bat` |
| **2. Start**, then open <http://127.0.0.1:8000> | `./start.sh` | `start.bat` |
| Run all tests, style and type checks | `./check.sh` | `check.bat` |

New computer or a problem? [Getting started](documentation/00-getting-started.md) explains every step.
The setup and all tests also run on
Windows, macOS and Linux [on GitHub](https://github.com/ZaidMirkar/edge-amr-fleet/actions) after each change.

## The dashboard

<table>
<tr>
<td width="50%"><img src="documentation/images/dashboard-right-of-way.jpg" alt="R02 reaches its drop station while R04 waits behind it"><br>
<b>Right of way.</b> R02 brings its load to the drop station. R04 waits behind it, marked with yellow dots.</td>
<td width="50%"><img src="documentation/images/dashboard-follow.jpg" alt="The camera follows one robot"><br>
<b>Follow a robot.</b> See its route, speed, battery, position error and the computing time it needs.</td>
</tr>
<tr>
<td><img src="documentation/images/dashboard-map.jpg" alt="2D map with blocked cells and planned routes"><br>
<b>2D map.</b> Planned routes, open jobs and two aisles that were just blocked by hand (white crosses).</td>
<td><img src="documentation/images/dashboard-analytics.jpg" alt="Charts of jobs, utilization, energy and reroutes"><br>
<b>Analytics.</b> Jobs, robot use, energy and reroutes while the fleet is running.</td>
</tr>
</table>

**Cause some trouble and watch the robots react:** block an aisle · send a person through the hall · break down a robot · switch off a radio ·
restrict a zone · press the emergency stop · start again with another method.

Every decision comes with its reason, made from the numbers the robot really used:

> **R06 is waiting** because R04 has priority for cell (3, 1).<br>
> **R03 rerouted** because cell (13, 1) is blocked.

## How it works

```mermaid
flowchart LR
  subgraph A["Robot 1"]
    direction TB
    a1[Sense<br/>and locate] --> a2[Plan<br/>a route] --> a3[Agree on<br/>right of way] --> a4[Safety<br/>shield] --> a5[Drive]
  end
  B["Robot 2<br/>same software"]
  C["Robot 3<br/>same software"]
  A <-->|"UDP: position, route,<br/>claims, bids"| B
  B <--> C
  A <--> C
  A -.-> D["Dashboard<br/>only observes"]
  B -.-> D
  C -.-> D
```

| Step | What the robot does | Method |
|---|---|---|
| **Locate** | Combines wheels, floor markers and lidar | Extended Kalman filter |
| **Plan** | Finds a route and avoids the announced routes of others in time | A*, D* Lite, SIPP |
| **Agree** | Enters a cell or aisle only after every robot nearby has agreed | Distributed claims (Ricart-Agrawala) |
| **Protect** | Never drives faster than it can stop within the space it sees | Independent safety shield |
| **Share work** | Bids for each job with its expected completion time | Auction, with records that merge after a radio gap |
| **Recover** | Resolves deadlocks, takes over the jobs of failed robots, recharges in time | Wait-for graph, timeouts, energy forecast |

The full explanation with examples you can run: [How the algorithms work](documentation/03-algorithms.md).

## Results

Time to finish all jobs, on identical seeds for every method. A positive number means the decentralized fleet was faster.

<img src="documentation/results/saving-by-fleet.png" alt="Time saved against stop-and-wait: 5.1% with 3, 7.8% with 5, 8.9% with 10 and 52.1% with 20 robots; the goal was 20%" width="75%">

| Situation | Robots | Pairs | Against stop-and-wait | Against a central planner |
|---|---|---|---|---|
| Normal operation | 3 | 30 | **5.1%** (2.7 to 7.4) | −1.0% (−3.1 to 1.1) |
| Normal operation | 5 | 30 | **7.8%** (6.0 to 9.7) | 1.0% (−1.2 to 3.0) |
| Normal operation | 10 | 30 | **8.9%** (5.7 to 12.5) | **8.4%** (6.2 to 10.8) |
| Normal operation | 20 | 8 | **52.1%** (44.6 to 56.8) | **23.8%** (18.8 to 29.5) |
| Blocked aisles | 10 | 10 | **26.8%** (11.4 to 43.2) | not compared |
| 10% of radio packets lost | 10 | 10 | **6.2%** (3.4 to 9.3) | not compared |
| 30% lost | 10 | 10 | **9.0%** (5.6 to 11.9) | not compared |
| 50% lost | 10 | 10 | **8.9%** (5.4 to 12.3) | not compared |
| Batteries at 30% | 10 | 10 | **39.9%** (37.8 to 41.9) | not compared |
| Radio split for 60 s | 10 | 10 | −3.2% (−39.0 to 17.3) | not compared |
| One robot breaks down for good | 10 | 10 | −22.8% (−66.0 to 19.2) | not compared |

In brackets: 95% interval. Bold: the interval excludes zero.

- **The project's own goal of 20% was not reached in normal operation with 3, 5 or 10 robots.** It was passed with 20, where stop-and-wait jams: it
  finished only 1 of its 8 runs.
- With 3 and 5 robots there is no clear difference to the central planner.
- Unfinished runs count with the time limit of 1,200 s. With blocked aisles these were 3 of 10 for stop-and-wait.
- **A broken robot that nobody removes is the weak spot.** 5 of 10 runs did not finish (stop-and-wait: 4). In three, it stood on the last pickup or
  drop cell. In two, other robots blocked each other near it.
- **The radio split revealed a fault**, which is now corrected: one fleet had blocked itself for good. Repeated with the corrected code, the
  saving is 10.4% (5.6 to 15.3) and every run finishes.
- The central planner delivered 130 of 600 jobs when its computer lost the radio. The decentralized fleet has no such computer.
- All 624 planned trials are complete. The optional learned policy brought no measurable gain (0.8%, −1.6 to 3.1).

Everything else: [all tests and simulations](documentation/04-results.md) · [paper](documentation/latex/paper.pdf) ·
[complete report](documentation/latex/report.pdf) · [raw data and charts](documentation/results/README.md)

## More commands

First activate the environment, in each new terminal: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | Purpose |
|---|---|
| `python -m backend.main dashboard --robots 8 --tasks 40 --method B0` | Another fleet size or method |
| `python -m backend.main --config configs/layouts/small.yaml dashboard --robots 3` | [Another warehouse](configs/README.md) |
| `python -m backend.main dashboard --host 0.0.0.0` | Let other devices open it. There is **no login**: use only a trusted network |
| `python -m backend.main distributed` | Three robot processes without a dashboard |
| `python -m experiments.evaluate` | The main experiment. Takes hours and can be continued after a stop |

## New here?

| You want to | Go to |
|---|---|
| Install it and try it for an hour | [Getting started](documentation/00-getting-started.md), with a learning path, exercises and a glossary |
| Understand the algorithms | [How the algorithms work](documentation/03-algorithms.md), step by step |
| Find your way in the code | [Backend guide](backend/README.md). Every package has its own page with an experiment and questions |
| Prepare a report or viva | [Project report](documentation/02-project-report.md), with likely questions |

## Project structure

```text
edge-amr-fleet/
├── backend/          robot software, simulated warehouse, dashboard server
├── frontend/         dashboard (React, three.js)
├── configs/          settings and warehouse layouts
├── experiments/      evaluation, measurements, statistics
├── tests/            automated tests
├── documentation/    paper, report, design, results
├── docker/           container files      (not verified)
├── ros2_ws/          ROS 2 adapter       (not verified)
├── tools/            what the scripts below do, for every system
├── .github/          runs the checks on Linux, macOS and Windows
├── setup.sh, .bat    prepares a new computer
├── start.sh, .bat    starts the dashboard
├── check.sh, .bat    runs all checks on this computer
├── pyproject.toml    Python packages and tool settings
└── PROJECT_STATUS.md what is done, what is not
```

Every folder has its own guide. The main ones: [backend](backend/README.md) · [frontend](frontend/README.md) · [configs and layouts](configs/README.md) ·
[experiments](experiments/README.md) · [tests](tests/README.md) · [documentation](documentation/README.md) · [docker](docker/README.md) ·
[ros2_ws](ros2_ws/README.md)

## Read more

| Document | Content |
|---|---|
| [Research paper, PDF](documentation/latex/paper.pdf) | The work and its results |
| [Complete report, PDF](documentation/latex/report.pdf) | All documents in one |
| [Architecture](documentation/01-architecture.md) | Design and evaluation plan, written first |
| [Project report](documentation/02-project-report.md) | All topics for a report or viva, with likely questions |
| [Hardware deployment](documentation/hardware-deployment.md) | Raspberry Pi, Jetson, network, ROS 2 |
| [Project status](PROJECT_STATUS.md) | What is done and what is not verified |

## Contributing

Run `./check.sh` or `check.bat` before a change is committed. Robot code must never import `backend.simulation`, and no result may be stated without
the data that reproduces it.
