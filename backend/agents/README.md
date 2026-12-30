# Agents: the program inside each robot

## The idea

One `RobotAgent` is the whole brain of one robot. Twenty times a second it gets a sensor frame and the messages that arrived, and returns a wheel command and messages to send. It never sees the simulator or another agent, so the same program could run on a real robot.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), sections 1, 3, 4 and 10.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.agents.localization import Localizer
>>> from backend.core.config import load_config
>>> from backend.core.types import Odometry, Pose
>>> me = Localizer(Pose(0.0, 0.0, 0.0), load_config().sensors)
>>> before = me.xy_std
>>> me.predict(Odometry(distance=1.0, dtheta=0.0, v=1.0, w=0.0))
>>> round(me.pose.x, 2), me.xy_std > before    # moved 1 m, and less certain than before
(1.0, True)
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_agent.py` | One robot: position, driving, obstacles, wrong messages |
| `python -m backend.main distributed --robots 3 --seconds 10` | Three robot programs start. Their process numbers and UDP ports are printed |
| `python -m backend.agents.node --help` | The options for running one robot program on its own computer |

## Files

| File | Purpose |
|---|---|
| `agent.py` | One control step: sense, listen, decide, protect, tell |
| `localization.py` | Where am I? Kalman filter with markers and lidar |
| `perception.py` | Which cells are blocked by something that is not on the plan? |
| `mission.py` | Which job, when to charge, where to park |
| `navigator.py` | Which route, whom to let go first, how to get out of a jam |
| `tracking.py` | Turns a route into wheel speeds |
| `site_rules.py` | Emergency stop and restricted zones |
| `decision_log.py` | Turns decisions into sentences |
| `node.py` | Runs one agent as its own process with a real network socket |

## Think about it

1. Read `RobotAgent.step`. Why is the shield applied after the tracker and not before?
2. What does a robot do that has just been switched on, before it moves? Look for `boot_wait`.
3. `node.py` can leave without a word when its computer fails. How do the other robots notice, and after how long?
