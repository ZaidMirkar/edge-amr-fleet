# Phase 8: Battery Management and Fleet Failure Recovery

## 1. What this phase delivers

Robots only accept jobs they have the energy for, share chargers without a scheduler, and take over the work of robots
that fail.

## 2. Energy check before a job

    E_now − E(finish current job) − E(to pickup) − E(to drop, loaded) − E(to charger) ≥ 12% of capacity

The estimate assumes top speed throughout plus one acceleration every 10 s. A test confirms that it is on the safe side of
the simulator's real consumption.

## 3. Charging

| Level | Behaviour |
|---|---|
| Below 25% when idle, or no open job is affordable | Drive to a charger |
| Safe trip to a charger in danger (6% reserve) | Give back unstarted jobs and go at once. A loaded robot delivers first, since that energy was already set aside |
| 60%, others waiting | Leave |
| 90% | Leave |

**Sharing chargers.** Each robot broadcasts the charger it wants and its battery level *when it set off*. The lowest level
goes first. A robot that finds no charger free waits in its own parking bay, not in a lane.

## 4. When a robot fails

| Time after the last message | What the others do |
|---|---|
| 1 s | Mark it SUSPECT |
| 3 s | Mark it LOST and treat its last position as blocked |
| 10 s (7 s lease) | Put its **unstarted** jobs back on offer, with a new epoch |

A load that is **on** the failed robot cannot be taken over by software. It is reported as *stranded* and a person has to
help. The system never counts it as delivered.

If the robot was only out of contact, it keeps working. When contact returns, the merge rule decides. If it restarts with
a load on board, it recognizes the load and finishes the delivery.

## 5. File by file

| File | Purpose and details |
|---|---|
| `backend/battery_management/energy.py` | `EnergyModel`: trip energy and the check above |
| `backend/battery_management/__init__.py` | Package description only |
| `backend/agents/mission.py` | `_affordable`, `_emergency`, `_choose_charger`, `_watch_lost_owners`, `_sync_with_records` |
| `backend/simulation/world.py`, `physics.py` (Phase 2) | Real consumption and charging, with a slower rate when nearly full |
| `backend/simulation/faults.py` (Phases 2 and 4) | `fail_robot`, `recover_robot` |
| `tests/test_tasks.py` | Takeover, stranded load, energy estimate, charging, long shift |

## 6. Problems found and fixed

| Problem | Fix |
|---|---|
| Two robots kept swapping chargers on the way, because their levels changed | The level is fixed when the trip starts |
| A robot starting with a low battery crashed, as it had no position yet | The mission waits for the navigator |
| A failure and restart within one control step went unnoticed | The fleet runner tracks failures explicitly |

## 7. Known limits

- The battery is 60 Wh so that charging matters in short runs. Energy figures must not be compared with real robots.
- Battery ageing and temperature are not modelled.
- Charger sharing is a priority rule, not an optimal schedule.

## 8. How to run

```bash
pytest tests/test_tasks.py -k "battery or batteries or energy or empty or failed"
```
