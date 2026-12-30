# Getting Started

For students who see this project for the first time. You need basic Python. Robotics knowledge is not required.

## 1. Set up a new computer

| Needed | Version | For |
|---|---|---|
| Python | 3.12 or newer | Everything |
| Node.js | 20.19 or newer in version 20, otherwise 22.12 or newer | Building the web page |
| Memory, disk | 8 GB, about 1 GB free | More memory is better for many robots |
| Tectonic or latexmk | Any recent | Only to rebuild the PDFs |

An internet connection is needed once, for the installation. After that the project works offline.

### macOS

Install [Homebrew](https://brew.sh), then:

```bash
brew install python@3.12 node
```

### Ubuntu 24.04 or newer

```bash
sudo apt update && sudo apt install python3 python3-venv git curl
```

The Node.js that Ubuntu 24.04 offers is too old. Follow the instructions for version 22 at [nodejs.org](https://nodejs.org/en/download).

### Windows 10 or 11

No Linux subsystem is needed. Open *Command Prompt* and type:

```bat
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
```

Then open a **new** Command Prompt, so that it finds the new programs. The installers from [python.org](https://www.python.org/downloads/)
(tick *Add python.exe to PATH*) and [nodejs.org](https://nodejs.org/en/download) work as well. Put the project in a folder with a short path
such as `C:\work`, because Windows limits the length of paths.

### Then: install and start

| | macOS, Linux | Windows, Command Prompt |
|---|---|---|
| Go to the project | `cd edge-amr-fleet` | `cd edge-amr-fleet` |
| Install, once | `./setup.sh` | `setup.bat` |
| Start the dashboard | `./start.sh` | `start.bat` |
| Run all checks | `./check.sh` | `check.bat` |
| Activate the environment | `. .venv/bin/activate` | `.venv\Scripts\activate.bat` |

Open <http://127.0.0.1:8000>. `Ctrl+C` stops everything. If Windows then asks *Terminate batch job (Y/N)?*, answer `Y`.

**Activate the environment in each new terminal** before you type a command that begins with `python -m` or `pytest`. After that these
commands are the same on every system. The scripts above do not need it. In PowerShell, write `.\setup.bat` instead of `setup.bat`.

The setup only writes into the project folder. To remove everything it installed, delete `.venv` and `frontend/node_modules`.

> **What has been tried:** the project was developed and tested on macOS with an M1 processor. The code for Windows and Linux passes the type
> checks for those systems, and tests imitate the known differences, but nobody has run it there yet. The [check on GitHub](../.github/workflows/check.yml)
> runs setup and all tests on all three systems as soon as the project is uploaded. Look at its result first.

### What differs between the systems

| Difference | Where it is handled |
|---|---|
| Windows cannot politely ask a program to end, except with Ctrl+Break | `backend/core/system.py` |
| Memory use is read in another way on each system | `backend/core/system.py` |
| Windows reports a stopped robot as an error on the *receiver's* socket | `receive` in `backend/communication/udp.py` |
| One of the clocks of Windows moves in steps of 16 ms | `backend/core/clock.py` uses the finer one |
| Text files are not UTF-8 by default on Windows | Each `open` names the encoding; the style check enforces it |
| Line endings: `.bat` needs CRLF, `.sh` needs LF | `.gitattributes`, `tests/test_system.py` |

## 2. If something does not work

| Message or symptom | Reason and remedy |
|---|---|
| `python: command not found` or `No module named backend` | The environment is not active. See the table above |
| Windows opens the Microsoft Store when you type `python` | Python is not installed, or the terminal was opened before the installation |
| `Activate.ps1 cannot be loaded` or `npm.ps1 cannot be loaded` | PowerShell blocks scripts. Use Command Prompt |
| Windows asks about the firewall | Not needed on your own computer. Allow *private networks* only if other devices should open the dashboard |
| `requires a different Python` | Python is older than 3.12 |
| Vite asks for a newer Node.js | See the table above; check with `node --version` |
| The robots run but there is no web page | It has not been built: `cd frontend && npm ci && npm run build` |
| `Address already in use` | Another dashboard is running. Stop it, or add `--port 8001` |
| `Permission denied` with port 80 | Low port numbers are protected on Linux. Use 8000 |
| The 3D view stays empty or is slow | Switch to *Map* in the toolbar, or use fewer robots: `--robots 3` |
| Robots move in jerks | The computer is too busy. Use fewer robots and close other programs |
| A test in `test_distributed` or `test_operator` fails now and then | These run in real time. Repeat them when the computer is not busy |

## 3. Your first hour

1. Start the dashboard and click a robot. Read the sentences under *Decisions*. Each one comes from numbers the robot really used.
2. Block an aisle with the obstacle tool. Which robots change their route, and how do the others learn about it?
3. Cut the radio of one robot. What do the others do after 3 seconds?
4. Send a person from one aisle to the next. The preview shows the way around the racks.
5. Break down a robot that carries a load, and one that does not. What is the difference?
6. Start a new run with *stop-and-wait* and watch the crossings.

## 4. Learning path

| Step | Read | Then try |
|---|---|---|
| 1 | [How the algorithms work](03-algorithms.md), section 1 | The first hour above |
| 2 | Sections 2 and 6, [planning](../backend/planning/README.md) | Block other cells in the examples |
| 3 | Section 8, [collision avoidance](../backend/collision_avoidance/README.md) | Two robots, one aisle: `pytest tests/test_coordination.py -k head_on` |
| 4 | Section 5, [communication](../backend/communication/README.md) | Raise the packet loss in a [settings file](../configs/README.md) |
| 5 | Sections 9 to 12 and the other [backend](../backend/README.md) guides | The questions at the end of each guide |
| 6 | Section 16, [all results](04-results.md), [paper](latex/paper.pdf) | `python -m experiments.layouts small` and the other [experiments](../experiments/README.md) |

Read the code from the inside out: start with `RobotAgent.step` in `backend/agents/agent.py`. It is short and calls everything else.

## 5. Exercises

| Level | Exercise | How to check it |
|---|---|---|
| Easy | Design your own warehouse in a YAML file | `python -m backend.main --config YOUR.yaml layout`, then the dashboard |
| Easy | Make corners cheaper in the settings (`planning.turn_time: 0.5`). What happens to the routes? | Compare runs with the same `--seed` |
| Medium | Add a sentence to the decision log for a case that has none | `pytest tests/test_agent.py` |
| Medium | Let robots slow down before blind corners. What does it cost in time? | `pytest tests/test_coordination.py`, then several seeds |
| Hard | Send messages only to robots nearby. When is that dangerous? | The network traffic, and `pytest tests/test_right_of_way.py` |
| Hard | Write a better stop-and-wait baseline that does not jam with 20 robots | Seeds from 101, never 1 to 30 |

Change one thing at a time and run `./check.sh` (`check.bat`) afterwards. One faster run proves nothing. Compare at least ten seeds.

## 6. Words used in this project

| Word | Meaning |
|---|---|
| AMR | Autonomous mobile robot: finds its own way, without rails or lines |
| Edge | Computed on the robot itself, not in a cloud |
| Agent | The program that controls one robot |
| Peer | Another robot, from the point of view of one robot |
| Claim | A robot's announced wish to use a cell or aisle |
| Lidar | A sensor that measures distances with a turning laser beam |
| Odometry | Movement estimated from the turning of the wheels |
| Pose | Position and direction |
| Seed | Start number of the random generator. The same seed gives the same run |
| Baseline | A simpler method to compare with |
| Makespan | Time from the start until the last job is finished |
| Deadlock | Robots waiting for each other in a circle |
| Partition | The radio network falls into parts that cannot hear each other |
| Lockstep | All robots calculate in turn with one shared clock, so runs can be repeated |
| Gateway | The program between the robots and the web page. It only observes |

## 7. If you use this for your own report

The numbers come from this simulator on one map. State that, together with the seeds and the version of the code. Repeat a result
yourself before quoting it: each entry of the [evidence log](evidence-log.md) names its command. Follow the rules of your
college for using the work of others.
