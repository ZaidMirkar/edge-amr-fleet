# Simulation: robots that do not exist

## The idea

A stand-in for reality: wheels with limits, noisy sensors, a battery, a radio that loses packets, and faults on demand. The robot program cannot look inside. It gets only what sensors and radio would deliver.

In **lockstep** mode all robots share one process and one clock. Runs are repeatable and faster than real time, so all experiments use it. The **dashboard** instead starts one process per robot in real time.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.core.config import load_config
>>> from backend.environment.layout import StationKind
>>> from backend.simulation.fleet import Fleet
>>> from backend.simulation.workload import make_tasks
>>> fleet = Fleet(load_config("configs/layouts/small.yaml"))
>>> hall = fleet.world.layout
>>> for name, bay in zip(["R01", "R02"], hall.stations_of(StationKind.PARKING)):
...     robot = fleet.add_robot(name, bay.cell)
>>> fleet.add_tasks(make_tasks(hall, seed=1, count=2))
>>> fleet.run(150)
>>> len(fleet.completed), fleet.world.count("robot_collision")
(2, 0)
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m backend.main demo` | A scripted run without robot programs. Writes a picture and a table to `output/` |
| `python -m backend.main bench` | How fast the simulator is on your computer |
| `python -m backend.main warehouse --port 9750` | A live warehouse without a web page. Stop it with Ctrl+C |
| `python -m pytest tests/test_simulation.py` | Motion, contacts, sensors, faults, repeatability |

## Files

| File | Purpose |
|---|---|
| `world.py` | True positions, collisions, loads |
| `physics.py` | Motion, braking and battery |
| `sensors.py` | Odometry, lidar and markers with noise |
| `network.py` | Loss, delay, bursts, interruptions |
| `faults.py` | Breakdowns and blocked cells at chosen times |
| `fleet.py` | Several robots in lockstep |
| `lockstep.py` | The clockwork of a lockstep run |
| `workload.py` | Random but repeatable jobs and starts |
| `central.py` | Baseline B1, the central planner |
| `session.py` | A run that the dashboard can control |
| `server.py` | Offers simulated bodies to robot processes |
| `trace.py` | Records a run |
| `render.py, demo.py` | Picture and demonstration of the simulator |

## Think about it

1. Name three things a real warehouse has and this simulator does not.
2. Why may robot code never import this package? Which test makes sure of it?
3. Increase the packet loss in the example with `overrides={"network": {"loss": 0.5}}`. What changes?
