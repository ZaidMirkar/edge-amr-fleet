# HAL: the border between program and robot

## The idea

HAL means hardware abstraction layer. The robot program knows only four actions: wait, read sensors, write a command, emergency stop. Whoever implements them, a simulator or a real machine, can be driven by the same program.

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_agent.py -k hardware` | The template refuses to pretend that it is a robot |
| `python -m pytest tests/test_distributed.py -k wire` | Sensor data survives the way between two programs |

## Files

| File | Purpose |
|---|---|
| `driver.py` | The interface every robot body must offer |
| `remote.py` | Connects to a simulated body in another process |
| `hardware_template.py` | Start here for a real robot. It refuses to run until it is filled in |

## Think about it

1. Which parts of the project would you have to change for a real robot, and which not?
2. Why does the template raise an error instead of returning invented sensor values?
