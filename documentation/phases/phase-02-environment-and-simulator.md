# Phase 2: Warehouse Environment and Simulator

Completed 2026-12-30. Measured results are in [`../evidence-log.md`](../evidence-log.md).

## 1. What this phase delivers

A deterministic 2D warehouse with realistic robot motion, noisy sensors, batteries, loads, obstacles and scheduled
faults. There is **no robot intelligence yet**. The demo uses a scripted driver that reads the true position and
avoids nothing.

## 2. How one tick works

<!-- figure: tick | One control step of the simulator -->
```mermaid
sequenceDiagram
  participant F as FaultSchedule
  participant W as World
  participant C as Controllers
  Note over F,C: every 50 ms (20 Hz control)
  F->>W: apply due faults
  W->>C: SensorFrame per working robot (noisy)
  C->>W: VelocityCommand (v, w)
  loop 2 physics steps of 25 ms (40 Hz)
    W->>W: accelerate, move, check contacts, use energy
  end
```

Lidar data arrives on every second control tick (10 Hz). All controllers see the same instant. A command takes effect
in the next physics step, so computing delay is **not** simulated yet.

## 3. File by file

### Configuration and packaging

| File | Purpose and details |
|---|---|
| `pyproject.toml` | Package definition. Robots need only NumPy and PyYAML; Matplotlib and the test tools are optional extras. Also configures pytest, Ruff and strict typing in mypy |
| `configs/default.yaml` | Every tunable value, in SI units. The battery is deliberately small (60 Wh) so charging matters in a short run |
| `.gitignore` | Excludes the virtual environment, caches and `output/` |

### `backend/core`: shared building blocks

| File | Purpose and details |
|---|---|
| `types.py` | `Cell`, `Pose`, `OperatingState`, `VelocityCommand` and the sensor messages. `SensorFrame` is everything an agent may know about the world; ground truth must never be added to it |
| `config.py` | Loads YAML into frozen dataclasses. Unknown keys, missing keys, wrong types and impossible values raise `ConfigError`. Checks relationships too: the robot must fit an aisle, and the three rates must divide evenly |
| `clock.py` | `Clock` interface with `VirtualClock` and `WallClock`. Virtual time is an integer tick count divided by the rate, so it cannot accumulate rounding error |
| `rng.py` | `stream(seed, name...)` gives an independent generator per name. Uses CRC32 because Python's own `hash()` changes between runs. Adding a robot does not alter another robot's noise |
| `geometry.py` | Angle wrapping, rate limiting, disc-to-cell gap and the two ray casters. The grid caster uses the Amanatides-Woo walk, which crosses one cell border per step and so cannot skip a cell |

### `backend/environment`: the building

| File | Purpose and details |
|---|---|
| `layout.py` | Builds the map from config: 39 x 24 cells, two rack blocks, 22 one-robot aisles (A1-A11, B1-B11), three cross aisles and 38 bays. Every free cell belongs to exactly one named zone, which later phases use for right-of-way and congestion. Rejects configs with too many stations |
| `obstacles.py` | `MovingObstacle`: a disc patrolling between waypoints. By default it stops for robots ahead. `yields=False` breaks the safety assumption on purpose, for stress tests. `Disc` is what it is told about others: place, size and velocity |
| `people.py` | `Person`: walks between places and back. Finds the way with breadth-first search over free cells, shortens it where a straight walk keeps 5 cm from racks, and plans again when an obstacle is dropped or cleared. Waits 2.5 s behind something, then goes around or turns back. Does not step into the stretch a moving robot needs to stop (`braking_path`). `nearest_free` turns a click on a rack into the floor beside it |

Zone names: `A3` aisle 3 in the south block, `X1-3` its intersection with cross aisle 1, `C1-3` cross-aisle section,
`A-W` west side lane. Bays: `DR` drop, `CH` charger, `LD` loading, `PK` parking.

### `backend/simulation`: the physical world

| File | Purpose and details |
|---|---|
| `physics.py` | Limits acceleration, braking and turning; moves along exact arcs; computes power draw and charge rate |
| `sensors.py` | The only path from truth to agents. Odometry, floor markers, 120-beam lidar and battery gauge, each with its own random stream |
| `world.py` | Holds ground truth and advances it. Detects contacts and near misses, moves items, drains batteries. Never prevents a collision or advises a robot. Nothing can move into a rack, people included |
| `faults.py` | Timed disturbances: fail or recover a robot, block or unblock cells, add or remove an obstacle. Unknown names are rejected. Communication faults come with the network in Phase 4 |
| `lockstep.py` | The deterministic runner shown above |
| `trace.py` | Records true motion, writes CSV and computes a SHA-256 digest. Equal digests mean bit-identical motion |
| `demo.py` | Scripted driver for testing the simulator. It reads the true pose, so it must never be used as an agent |
| `render.py` | Draws the map and paths to PNG, for at most three coloured robots |

### Entry point and tests

| File | Purpose and details |
|---|---|
| `backend/main.py` | Commands `layout`, `demo` and `bench` |
| `backend/__init__.py` and package `__init__.py` files | One-line package descriptions, no logic |
| `tests/conftest.py` | Shared config and world fixtures |
| `tests/test_core.py` | Config errors, random streams, clock drift, geometry. The ray caster is compared with a slow millimetre-stepping reference on random maps |
| `tests/test_environment.py` | Five layout variants: every free cell reachable and in exactly one zone. Stations, markers, obstacles |
| `tests/test_simulation.py` | Stopping distance, motion limits, contacts, battery, items, sensor statistics, repeatability, and the rule that agent code cannot import the simulator |

## 4. Models

**Motion.** Velocities move towards the command by at most 0.8 m/s² (accelerating) or 1.0 m/s² (braking). With turn
rate w ≠ 0 and r = v/w, the pose follows an exact arc:

    x' = x + r (sin(θ + w·dt) − sin θ)
    y' = y − r (cos(θ + w·dt) − cos θ)
    θ' = θ + w·dt

**Odometry.** For distance s and turned angle φ since the last reading, noise variance grows in proportion to motion:

    measured distance = (1 + b)·s + N(0, 0.01²·s)
    measured turn     = φ + N(0, 0.01²·φ) + N(0, 0.005²·s)

The scale error b is fixed per robot, drawn once with standard deviation 0.01.

**Floor markers.** A robot within 0.25 m of a marker gets one pose fix per visit, with 1 cm and 0.01 rad noise. 10% of
visits give no reading. Markers sit on every second cell in a checkerboard.

**Battery.** Power is `40 + max(0, (m + payload)(c_r·g + a)·v)/0.7` watts. Charging is 600 W up to 80%, then falls
linearly to 10% of that at full charge.

**Contacts.** If a step would push two bodies further into each other, both are held at their previous position and
stop. One event is logged per contact. It can be logged again only after the gap exceeds 5 cm.

**Near miss.** Clearance below 0.2 m while the gap is shrinking, counted once per approach. An approach that becomes a
collision may log both, on different steps.

## 5. Problems found and fixed

| Problem | Fix |
|---|---|
| One head-on collision was counted 4 times, because the robots separated by a hair and touched again | A contact ends only when the gap exceeds 5 cm. This would have corrupted the main safety metric |
| 20 robots ran at only 33 times real time | Skipped distant pairs, out-of-range lidar targets and mid-cell rack checks. Now 57 times, with an identical digest |

## 6. Known limits

- Robots are perfect discs and wheels never slip. Turning on the spot uses no extra energy.
- Lidar scans are instantaneous and never miss an object. Markers are always unambiguous.
- A collision stops robots instead of modelling damage or pushing. Any collision counts as a failure anyway.
- Parameters are plausible but were not fitted to a specific commercial robot.

## 7. How to run

```bash
cd edge-amr-fleet
python3.12 -m venv .venv && . .venv/bin/activate      # or ./setup.sh, on Windows setup.bat
pip install -e '.[dev]'
python -m backend.main layout     # print the map
python -m backend.main demo       # writes output/phase02_demo.csv and .png
python -m backend.main bench      # simulator speed
pytest
```

## 8. Viva questions

**Why not use Gazebo?** It is heavier, slower, and needs Linux in practice. The research question is coordination, which
needs many repeatable trials more than detailed 3D physics.

**Is the simulator a hidden central controller?** No. It only applies wheel commands and returns noisy measurements. A
test fails if any agent-side code imports it.

**Why 40 Hz physics?** It divides evenly by the 20 Hz control and 10 Hz lidar rates. At top speed a robot moves 3.75 cm
per step, about a tenth of its radius.
