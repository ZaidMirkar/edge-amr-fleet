# Phase 6: Collision Avoidance, Right-of-Way and Deadlock Recovery

## 1. What this phase delivers

Robots now choose their own routes, agree on who goes first, predict conflicts, and get themselves out of deadlocks. The
stop-and-wait baseline (B0) is included and uses the same body, sensors and cell locks.

## 2. Three layers of protection

| Layer | Question it answers | Needs messages? |
|---|---|---|
| Time-aware planning (SIPP) | How do I avoid meeting anyone? | Yes |
| Right-of-way claims | May I enter this cell now? | Yes |
| Safety shield | Can I still stop? | **No** |

If the first fails, the second catches it. If both fail, the third stops the robot.

## 3. Right-of-way protocol

Each STATE message carries the sender's claims and, for each peer, the number of the newest claim it has processed. A
robot takes a cell when every nearby peer

1. has processed its claim, and
2. shows in that same message no conflicting hold and no winning claim.

**Why it is safe.** Suppose robot i takes a cell. Every peer j had already processed i's claim, and j neither held the cell
nor had a stronger claim. If j wants the cell later, j needs an acknowledgement that i sends after seeing j's claim, and
that same message shows that i holds the cell. A lost packet only causes delay, because the next one repeats everything.

A randomized test runs 2 to 5 robots with up to 70% packet loss and random delays, and checks after every step that no
cell has two holders.

**The argument assumes no peer is written off as LOST.** A robot silent for over 3 s is ignored by the protocol, so
from then on safety rests on the shield and reduced speed.

**Who wins?** The claim with the higher score, which is the cost of giving way:

    score = 10 · (5 · urgency + waiting time + detour if the aisle is denied, at most 30 s)

Ties go to the alphabetically first ID. Scores only rise while waiting, so nobody starves.

**Aisles** are claimed together with their direction. Robots may follow each other but not meet head-on. An aisle is claimed
*before* entering the crossing in front of it, so a waiting robot never blocks the exit.

**Changes made later, in Phase 7.** Three rules were added after full job workloads exposed problems:

- *Unavoidable cells stay claimed.* A robot never gives back a cell that lies within its braking distance. Before this
  rule, two robots once held the same cell, collided and stayed stuck.
- *Bays get an apron.* A robot waiting for a bay stops two cells away, so the robot inside can drive out. The
  stop-and-wait baseline keeps its simpler one-cell rule.
- *Only refusals count as waiting.* A missing acknowledgement no longer looks like a deadlock.

Every trial now also counts cells held by two robots that are in contact with each other. The number must be 0.

## 4. Choosing between waiting and rerouting

Once a second, each robot computes the timing of its current route against peers' announced paths and compares it with
the best alternative. It switches only if that saves more than 2 s, which prevents flip-flopping.

It respects the whole path of a stronger peer. For a weaker peer it respects only what that robot cannot undo, because
the weaker one will plan around it. This stops two robots from dodging each other for ever.

## 5. Deadlock

Every robot publishes whom it is waiting for. Each builds the wait-for graph and searches it for a cycle through itself. A
cycle lasting 1 s is treated as real. The member with the weakest claim backs away to the nearest wide-lane cell on
nobody's path, waits 3 s and tries again. All members apply the same rule to the same data, so they pick the same robot. If
it is boxed in, it says so and the next one goes.

## 6. When contact is lost

| Situation | Behaviour |
|---|---|
| One peer silent for 3 s | Its last position is treated as blocked until lidar shows otherwise. Speed is limited to 0.8 m/s wherever it could have crept to |
| Everyone silent | Drives on sight at 0.5 m/s with a wider shield |
| Contact returns | Claims and paths are exchanged with the next messages. No special step is needed |

## 7. File by file

| File | Purpose and details |
|---|---|
| `backend/collision_avoidance/right_of_way.py` | `ClaimBook`, the protocol above. `PeerView` is the coordination part of a peer's STATE |
| `backend/collision_avoidance/prediction.py` | Time-to-collision and the risk bound along two intended paths |
| `backend/collision_avoidance/orca.py` | ORCA velocity computation by linear programming. **Not used by the fleet**, see section 8 |
| `backend/deadlock_detection/wait_graph.py` | Cycle search, choice of victim, confirmation time |
| `backend/deadlock_detection/__init__.py` | Package description only |
| `backend/agents/navigator.py` | Route choice, needs along the path, hold-backs, recovery, silent robots, path forecast |
| `backend/agents/agent.py` (rewritten) | Connects senses, messages, navigator, tracker and shield. Publishes STATE, INTENT and HAZARD. A malformed message from a peer is counted, not fatal |
| `backend/agents/tracking.py` (changed) | Brakes in a straight line before turning sharply |
| `backend/agents/decision_log.py` (changed) | Rules for reroutes, priority, deadlock, retreat, isolation |
| `backend/simulation/demo.py` (changed) | `RouteFollower`: the driving stack without coordination, used to test the shield alone |
| `backend/core/config.py`, `configs/default.yaml` (changed) | `coordination` section. Its five switches turn the proposed method into B0 |
| `tests/test_right_of_way.py` | Mutual exclusion, priorities, cycles, prediction and ORCA against independent references |
| `tests/test_coordination.py` | Whole robots: head-on, crossing, blocked aisle, forced deadlock, no radio, dead robot, person, faulty peer |
| `backend/agents/site_rules.py` (Phase 9) | Emergency stop and restricted zones; closed cells are passed to the navigator |
| `experiments/stress.py` | Random-destination traffic in ten conditions |
| `experiments/operator_stress.py` | Random operator actions: breakdowns, repairs, people, blocked cells, zones, dead zones, loss, split networks, emergency stops |
| `experiments/orca_study.py` | ORCA on an open floor and in an aisle |

## 8. ORCA: implemented, evaluated, not used

ORCA brought 2, 4 and 8 robots across an open floor. With 12 robots in a perfect circle, and with 2 robots head-on in a 1 m
aisle, **nobody arrived within 60 s**. ORCA avoids contact but has no concept of who should give way. This warehouse is
mostly narrow lanes, so the fleet uses claims. The study also flatters ORCA, since its robots can move sideways.

## 9. Problems found and fixed

| Problem | Fix |
|---|---|
| A robot advertised cells beyond one it could not get, blocking the robot it was waiting for | Claims after a refusal are withdrawn |
| Robots each politely waited for the other's announced plan. The wait graph could not see it, and one group stood still for 59 s | Plan-based waiting is published too, and a robot waiting for me can no longer hold me up |
| A robot told to reverse at full speed turned while braking and touched a rack | It now brakes straight first |
| Under burst loss, waiting for a lost acknowledgement looked like a deadlock | Only real refusals enter the graph |
| A moving robot released a cell it could no longer avoid entering, which allowed two holders | Cells within braking distance are never released (`_committed`), with a regression test |
| **Found late, after the evaluation had started.** In the dashboard, a robot touched a rack and stayed stuck. It had probably been repaired between two cell centres, assumed it was on its line, and cut a corner into a bay | A slow robot that is more than 13 cm off its line first drives to the centre of its cell (`PathTracker._centre`), with a regression test |
| Planning took up to 9 ms when a goal was occupied indefinitely | That case is detected before searching |

## 10. Known limits

- Coordination alone gives little gain on this map with 10 robots (E6.2). With 22 aisles there is not much to
  coordinate.
- While robots are out of contact, a cell can have two holders. Only the shield protects them then.
- Prioritized planning is not optimal, and there is no formal proof that every deadlock is resolved.
- A walking person is not predicted, only avoided on sight.

## 11. How to run

```bash
pytest tests/test_coordination.py tests/test_right_of_way.py
python -m experiments.stress
python -m experiments.orca_study
```
