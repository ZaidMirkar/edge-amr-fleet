# Core: what everything else is built on

## The idea

Small, dependable tools: settings, basic types, geometry, clocks and random numbers. Two ideas matter most.

- **Settings are checked when they are loaded.** A misspelt name stops the program at once instead of giving strange results later.
- **Every random number has a named source.** The lidar noise of R01 and the packet loss use different streams. So the same seed gives the same run, and adding a robot does not change the luck of the others.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.core.config import load_config
>>> load_config(overrides={"robot": {"max_speed": 1.0}}).robot.max_speed
1.0
>>> from backend.core.rng import stream
>>> stream(1, "lidar", "R01").random() == stream(1, "lidar", "R01").random()
True
>>> stream(1, "lidar", "R01").random() == stream(1, "lidar", "R02").random()
False
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_core.py tests/test_system.py` | Settings, geometry, random numbers, differences between systems |

## Files

| File | Purpose |
|---|---|
| `config.py` | Reads and checks the YAML settings |
| `types.py` | `Cell`, `Pose`, sensor frames and commands |
| `geometry.py` | Angles, distances, ray casting |
| `clock.py` | Real clock and simulated clock |
| `system.py` | What differs between Windows, macOS and Linux: stopping programs, reading memory use |
| `untrusted.py` | Checks numbers and names that arrive from other computers |
| `rng.py` | Independent random streams from one seed |
| `methods.py` | The five compared methods as lists of settings |

## Think about it

1. Why would one shared random generator make a comparison of two methods unfair?
2. What could go wrong if the program ignored unknown settings?
