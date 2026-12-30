# Phase 7: Task Allocation and Traffic Management

## 1. What this phase delivers

Robots decide among themselves who does which job. A job source announces jobs, as a warehouse system would, but never
says who should do them. Crowded aisles make a job less attractive and a route more expensive.

## 2. Shared job records without a master copy

Every robot keeps a record of every job and repeats records to the others, 16 per message. When two versions differ, one
rule picks the winner:

1. Physical facts beat plans: *done*, then *stranded*, then *carried*.
2. Otherwise the higher epoch wins. The epoch rises each time a job is put back on offer.
3. Then an assignment beats an offer, then the lower bid, then the first robot ID.

The result does not depend on the order in which versions arrive or how often. So after a partition heals, all robots
reach the same record. A randomized test checks this.

Times are sent relative to "now", so robots need no common clock.

## 3. The auction

Every 0.25 s, each robot that can take another job

1. drops jobs its battery cannot cover (Phase 8),
2. estimates for each open job when it would have delivered it. This is its **bid**:
   `time until free + drive to pickup + load + drive to drop + unload + crowding`,
3. broadcasts its 10 best bids,
4. claims a job only if no robot it can hear bid less.

Among the jobs it may claim, it prefers

    rank = time to pickup − 0.05 · age − 0.5 · expected lateness        (lowest first)

so old and urgent jobs move forward. A robot that is delivering may already win its next job.

Robots that cannot hear each other may claim the same job. The merge rule settles that when they meet again: the loser
drops the job. If both have already driven to the pickup, only one finds the load there.

**Baseline rule (B0, P−).** Oldest job first, each to the nearest idle robot. Everyone can compute this from the
announced positions.

## 4. Traffic management

Each robot counts how many peers have announced to use an aisle within 15 s:

    factor = 1 + (users / capacity)²        capacity = aisle cells / 4

The factor raises planned driving time in that aisle and slightly raises the bid for a job there. Nobody assigns lanes.

## 5. File by file

| File | Purpose and details |
|---|---|
| `backend/task_allocation/tasks.py` | `Task`, `Status`, `merge`, `TaskBook` (records, choice of what to repeat), `pack` and `unpack` |
| `backend/task_allocation/auction.py` | `pick_task` for the auction and `nearest_idle` for the baseline. Pure functions |
| `backend/task_allocation/source.py` | Announces jobs for 5 s; afterwards robots pass them on |
| `backend/task_allocation/__init__.py` | Package description only |
| `backend/agents/mission.py` | What the robot is doing: idle, to pickup, picking, to drop, dropping, to charger, charging, to parking. Gives the navigator a goal and never steers |
| `backend/planning/fields.py` | Travel time from every cell to a goal, cached, so that bidding is cheap |
| `backend/agents/agent.py` (changed) | Sends and receives TASKS messages; `scripted` flag keeps the mission out of tests that set destinations by hand |
| `backend/agents/navigator.py` (changed) | `crowding()` |
| `backend/agents/decision_log.py` (changed) | Rules for won, yielded, reopened, stranded and unreachable jobs |
| `backend/core/methods.py` | The method names P, P−, B0+, B0 and B1, and what each switches off |
| `backend/core/config.py`, `configs/default.yaml` (changed) | `tasks` section |
| `backend/simulation/workload.py` | Random jobs from a seed |
| `backend/simulation/fleet.py` (changed) | Job source, delivered loads, robot failures and restarts |
| `tests/test_tasks.py` | Merge rule, auction, deliveries, partition, failure, battery |
| `experiments/trial.py` | One trial and its metrics |
| `experiments/tune.py` | Compares settings on seeds from 101 |
| `experiments/ideal.py` | Time without any traffic, for orientation |
| `experiments/parallel.py` | Spreads trials over processor cores |

## 6. Problems found and fixed

| Problem | Fix |
|---|---|
| A robot thought it had arrived because it was still at its *previous* goal, and tried to load there | "Arrived" now also compares the goal with the present destination |
| An emergency stop during loading was reported as a missing load | Attempts are counted instead of time, and the mission is frozen during a stop |
| The two-holder collision described in Phase 6 | See there |

## 7. Tuning, and what did not help

Settings were chosen on seeds 101 to 106 only. Tried **without** a clear gain, so left out or at their old values: claiming
four cells ahead, other lateness weights, a lower threshold for switching routes, a weaker keep-right preference, stronger
crowding in bids, and doing long jobs first. Numbers are in the evidence log (E7.x).

The remaining loss is mostly physical. With 10 robots, each robot spent about 57 s turning, 17 to 25 s being refused a
cell, and 38 to 53 s with no jobs left at the end.

## 8. Known limits

- The auction is greedy. It does not find the best overall assignment.
- During a partition two robots can drive to the same job, which wastes a trip.
- A job is lost only if every robot that knows of it fails.

## 9. How to run

```bash
pytest tests/test_tasks.py
python -m experiments.tune --seeds 3 --baseline
python -m experiments.ideal
```
