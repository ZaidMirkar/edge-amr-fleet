# Edge AMR Fleet

**Warehouse robots that coordinate directly with each other: no central server, no cloud.** Every robot plans its own route,
negotiates right of way, bids for jobs and avoids collisions on its own computer. A dashboard shows what happens and why, but the
fleet works without it.

![The simulated warehouse in the dashboard](documentation/images/dashboard-3d-overview.png)

> **This is a simulation project.** All results come from simulated robots. The parts for real hardware (ROS 2 adapter, Docker
> files, deployment guide) are written but have not been run on hardware.

## What it does

- **Peer-to-peer:** robots exchange positions, plans, claims and bids over UDP. There is no broker and no leader.
- **Right of way by agreement:** a robot enters a cell only after every robot nearby has agreed, and an independent safety shield
  keeps its speed low enough to stop in the space it can see.
- **Jobs by auction**, battery and chargers, deadlock recovery, failed robots, lost radio contact.
- **Reasons in plain words** for every decision.
- **Fair comparison** with a stop-and-wait baseline and a central planner on identical seeds.
- **[Nine warehouse layouts](configs/README.md)**, or your own in a few lines.

## Start

For Windows, macOS and Linux. Needs Python 3.12 or newer and, for the dashboard, Node.js 20.19+ or 22.12+. New computer or a problem?
See [Getting started](documentation/00-getting-started.md).

| | macOS, Linux | Windows |
|---|---|---|
| Install, into this folder only | `./setup.sh` | `setup.bat` |
| Start, then open <http://127.0.0.1:8000> | `./start.sh` | `start.bat` |
| Run all tests, style and type checks | `./check.sh` | `check.bat` |
| Before the commands below, in each new terminal | `. .venv/bin/activate` | `.venv\Scripts\activate.bat` |

Developed on macOS. Windows and Linux are supported in the code and in the [automatic checks](.github/workflows/check.yml), but the project
has not been run on them yet.

One process per robot starts. Things to try: block an aisle, send a person through the hall, break down a robot, cut the radio,
press the emergency stop, or start a new run with another method.

| Command | Purpose |
|---|---|
| `python -m backend.main dashboard --robots 8 --tasks 40 --method B0` | Another fleet size or method |
| `python -m backend.main --config configs/layouts/small.yaml dashboard --robots 3` | [Another layout](configs/README.md) |
| `python -m backend.main dashboard --host 0.0.0.0` | Let other devices open it. There is **no login**: use only a trusted network |
| `python -m backend.main distributed` | Three robot processes without a dashboard |
| `python -m experiments.evaluate` | The main experiment. Takes hours and can be continued after a stop |

![Following one robot](documentation/images/dashboard-3d-follow.png)

## New here?

| You want to | Go to |
|---|---|
| Install it and try it for an hour | [Getting started](documentation/00-getting-started.md), with a learning path, exercises and a glossary |
| Understand the algorithms | [How the algorithms work](documentation/03-algorithms.md), step by step with examples you can run |
| Find your way in the code | [Backend guide](backend/README.md). Every package has its own page with an experiment and questions |
| Prepare a report or viva | [Project report](documentation/02-project-report.md) and [all results](documentation/04-results.md) |

## Results

Time to finish all jobs, 30 paired seeds per fleet size, in simulation:

| Robots | Against stop-and-wait | 95% interval | Against the central planner | 95% interval |
|---|---|---|---|---|
| 3 | 5.1% less | 2.7 to 7.4 | 1.0% more | 1.1 less to 3.1 more |
| 5 | 7.8% less | 6.0 to 9.7 | 1.0% less | 1.2 more to 3.0 less |
| 10 | 8.9% less | 5.7 to 12.5 | 8.4% less | 6.2 to 10.8 |

The project's own goal of **20% was not reached**. No robot touched another robot or a rack in these trials. With 3 and 5 robots there is
no clear difference to the central planner. Trials with disturbances and 20 robots are still running. All figures:
[all results](documentation/04-results.md), [research paper](documentation/latex/paper.pdf).

## Structure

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
