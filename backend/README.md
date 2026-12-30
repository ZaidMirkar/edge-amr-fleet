# Backend

Python 3.12, fully typed. The robot's software and the simulated warehouse live side by side but are strictly separated:
**nothing a robot runs imports `simulation` or reads the simulator's truth.** The same agent drives a simulated body, a body in
another process, or (through `hal`) a real robot.

```text
                 sensor frames                    UDP packets
 robot body  ───────────────────►  agents/agent  ◄────────────►  agents on other robots
 (simulated   ◄───────────────────      │
  or real)       speed commands         ├─ localization, perception     where am I, what is in the way
                                        ├─ mission ─ task_allocation    which job, when to charge
                                        ├─ navigator ─ planning         which way, and when
                                        ├─ collision_avoidance          who goes first, can I stop
                                        └─ deadlock_detection           who has to back away
```

Each package has its own page with the idea, an experiment to run and questions. Start with [`agents/`](agents/README.md).

## Runs on every robot

| Folder | Files |
|---|---|
| [`agents/`](agents/README.md) | `agent.py` one control step · `node.py` the agent as a process · `mission.py` jobs, charging, parking · `navigator.py` route, right of way, recovery · `localization.py` Kalman filter · `perception.py` lidar to obstacles · `tracking.py` follows the route · `site_rules.py` emergency stop and zones · `decision_log.py` reasons in words |
| [`communication/`](communication/README.md) | `codec.py` packet format · `udp.py` sockets · `radio.py` what is sent when · `peers.py` who is reachable, how old is the news |
| [`planning/`](planning/README.md) | `sipp.py` route in space and time · `reservations.py` announced plans of others · `dstar_lite.py` repair after blockages · `astar.py` · `fields.py` travel times · `costs.py` the shared time model |
| [`collision_avoidance/`](collision_avoidance/README.md) | `right_of_way.py` cell claims · `prediction.py` conflicts ahead · `shield.py` always able to stop · `orca.py` studied, not used in the fleet |
| [`deadlock_detection/`](deadlock_detection/README.md) | `wait_graph.py` circles in "waits for" |
| [`task_allocation/`](task_allocation/README.md) | `auction.py` bids · `tasks.py` shared job records · `source.py` announces new jobs |
| [`battery_management/`](battery_management/README.md) | `energy.py` what a trip will cost |
| [`learning/`](learning/README.md) | `policy.py` optional learned weights. They can change preferences, never safety |
| [`hal/`](hal/README.md) | `driver.py` the interface to a body · `remote.py` body in another process · `hardware_template.py` empty starting point for real hardware, **not implemented** |
| [`core/`](core/README.md) | `config.py` settings · `types.py` · `geometry.py` · `clock.py` · `rng.py` seeds · `methods.py` proposed method and baselines |

## Simulated warehouse

| Folder | Files |
|---|---|
| [`environment/`](environment/README.md) | `layout.py` the map ([all layouts](../configs/README.md)) · `people.py` people who find their way · `obstacles.py` other moving things |
| [`simulation/`](simulation/README.md) | `world.py` the truth: motion, contacts, loads, chargers · `physics.py` · `sensors.py` noise · `network.py` loss, delay, dead zones · `faults.py` · `workload.py` jobs · `fleet.py` everything in one process, repeatable · `server.py` one process per robot · `session.py` obeys the dashboard · `central.py` baseline B1 · `lockstep.py`, `trace.py`, `render.py`, `demo.py` helpers |

## Dashboard server

| Folder | Files |
|---|---|
| [`gateway/`](gateway/README.md) | `observer.py` listens to the robots · `app.py` web server. It never coordinates; the fleet works without it |

## Commands

```bash
python -m backend.main dashboard      # warehouse and dashboard
python -m backend.main warehouse      # warehouse only, control port 9700
python -m backend.main distributed    # three robot processes, no dashboard
python -m backend.main layout         # print the map
python -m backend.main demo           # scripted drive with CSV and PNG
python -m backend.main bench          # speed of the simulator
```

`--config FILE` before the command chooses another [layout or settings](../configs/README.md), `--seed N` another random run.

Run them from the project's main folder. Activate the environment first: `. .venv/bin/activate`, on Windows
`.venv\Scripts\activate.bat`. `Ctrl+C` stops a command and all robot processes.

| Command | Options after the command (default) |
|---|---|
| `dashboard` | `--robots` (5), `--tasks` (25), `--method` `P`, `P-`, `B0+` or `B0` (`P`), `--port` of the web page (8000), `--host` (127.0.0.1), `--control-port` (9700, or a free one if that is in use) |
| `warehouse` | `--robots` (3), `--tasks` (12), `--method` (`P`), `--port` for control (9700), `--paused` waits for *Start* |
| `distributed` | `--robots` (3), `--seconds` (10) |
| `layout` | none |
| `demo` | `--seconds` (60), `--out` folder for the files (`output`) |
| `bench` | `--seconds` of each run (20) |

`--verbose` before the command prints more messages. Method `B1` exists only in the experiments. A hall cannot hold more robots than it
has parking bays.

## Physical rules of the simulator

- Robots are circles of 0.35 m, people circles of 0.25 m. Nothing passes through a rack, wall, obstacle, robot or person. Contacts
  stop the bodies and are counted.
- People walk around racks and obstacles, wait for robots and other people, and take another way if they are stuck. They look out
  for robots: they do not step into the stretch a moving robot needs to stop. **The robots' safety relies on this**, as it does
  on any real site, since no robot can stop for somebody who jumps out from behind a rack.
- Operators cannot make an obstacle or person appear inside the braking distance of a moving robot.
- Loads can only be picked up and dropped by a robot that stands still at the right cell.
