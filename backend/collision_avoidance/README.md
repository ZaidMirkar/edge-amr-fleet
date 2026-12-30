# Collision avoidance: who goes first, and when to brake

## The idea

Two independent layers. **Right-of-way** is an agreement by radio: a robot enters a cell only after all robots nearby have confirmed it. The **shield** needs no radio: it limits the speed so that the robot can always stop before what its lidar sees.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), sections 8, 10 and 14.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.collision_avoidance.right_of_way import outranks
>>> outranks((131, "R02"), (124, "R01"))    # the higher score goes first
True
>>> from backend.collision_avoidance.shield import safe_speed, stopping_distance
>>> [round(stopping_distance(v, brake=1.0, reaction=0.15), 2) for v in (0.5, 1.0, 1.5)]
[0.2, 0.65, 1.35]
>>> round(safe_speed(0.65, brake=1.0, reaction=0.15), 2)
1.0
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_right_of_way.py` | Claims, prediction and ORCA as separate parts |
| `python -m pytest tests/test_coordination.py -k head_on` | Two whole robots meet in one aisle |
| `python -m experiments.orca_study` | Why ORCA is not used in narrow aisles |

## Files

| File | Purpose |
|---|---|
| `right_of_way.py` | Claims, acknowledgements and scores |
| `shield.py` | Speed limit from the free distance |
| `prediction.py` | Time to collision and risk for the next 5 s |
| `orca.py` | Another well-known method, studied but not used |

## Think about it

1. Speed grows from 0.5 to 1.5 m/s. By what factor does the stopping distance grow, and why more than three?
2. The shield uses only half of the gap to an unknown object. Construct a case in which using all of it would end in a crash.
3. Read the proof at the top of `right_of_way.py`. Which step fails if a robot forgets its claims after a restart?
