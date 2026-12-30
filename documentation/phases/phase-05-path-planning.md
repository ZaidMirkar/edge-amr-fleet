# Phase 5: Multi-Agent Path Planning

## 1. What this phase delivers

Three planners sharing one travel-time model, each checked against an independent reference. They are connected to the
robots in Phase 6, because following a timed plan safely also needs right-of-way.

## 2. File by file

| File | Purpose and details |
|---|---|
| `backend/planning/costs.py` | `CostModel`: seconds per cell, per 90-degree turn and per U-turn, plus soft penalties for wrong-way driving and crowded zones. `LaneRules` derives the keep-right convention from the map |
| `backend/planning/astar.py` | A* over (cell, heading). Heading matters because turning takes as long as driving four cells |
| `backend/planning/dstar_lite.py` | Distances to the goal, repaired when cells are blocked or freed and when the robot moves |
| `backend/planning/reservations.py` | Which peer is expected in which cell and when. Converts that into free time gaps |
| `backend/planning/sipp.py` | `sipp` finds the cheapest timed path around reservations. `schedule` computes the timing of a fixed path |
| `backend/planning/__init__.py` | Package description only |
| `backend/core/config.py`, `configs/default.yaml` (changed) | `planning` section with calibrated times |
| `tests/test_planning.py` | 11 tests, mostly comparisons with slow but obviously correct reference searches |
| `experiments/motion_times.py` | Measures 200 drives and fits the travel-time model |
| `experiments/planner_speed.py` | Computing time and number of expanded states per planner |

## 3. The algorithms

**A\*** expands the state with the lowest `f = g + h`: cost so far plus an estimate of the rest. The estimate is Manhattan
distance times seconds per cell. It never exceeds the true cost, so the first path to reach the goal is optimal.

**D\* Lite** searches from the goal back to the robot. Each cell keeps two values: `g`, its last accepted distance, and
`rhs`, the best distance its neighbours currently offer. When a cell is blocked, only cells where the two disagree are
processed again.

**SIPP** is A* with time. For each cell it computes the gaps between other robots' reservations. Its state is (cell,
heading, gap), because within one gap an earlier arrival is never worse. Waiting is not a separate action: it appears
whenever the robot must wait for the next gap to open.

*Why robots cannot swap places:* a move holds both the old and the new cell until arrival. Two robots swapping would
each need a cell the other still holds.

## 4. Complexity and trade-offs

V is the number of free cells, E the moves between them, and I the number of (cell, gap) pairs.

| Planner | Worst case | Good at | Weak at |
|---|---|---|---|
| A* | O(E log V) | Simple and optimal alone | Ignores other robots |
| D* Lite | O(E log V) per change, usually far less | Small map changes | More bookkeeping |
| SIPP | about O(I log I) expansions, up to 4 headings each | Avoiding conflicts before they happen | Only as good as peers' messages. Planning one robot after another is neither optimal nor complete for the fleet |

Measured times and search effort are E5.3 to E5.5 in the evidence log. **D\* Lite's distances did not speed SIPP up on a clear
map.** Manhattan distance is already nearly exact there. D* Lite is kept for blocked aisles and unreachable goals.

## 5. Calibration

Planned times must match reality, or reservations are useless. 200 simulated drives gave 0.672 s per cell, 2.670 s per
corner and 1.649 s for starting and stopping. The config uses 0.67 and 2.7.

## 6. Known limits

- A turn has a fixed time regardless of speed. The fit error is 0.17 s RMS, covered by safety margins on reservations.
- `schedule` is greedy: it may report a fixed path as impossible although waiting earlier would have worked.

## 7. How to run

```bash
pytest tests/test_planning.py
python -m experiments.motion_times
python -m experiments.planner_speed
```

## 8. Viva questions

**Why SIPP and not a grid with time steps?** Robots accelerate and turn, so moves do not fit equal time steps. SIPP uses
continuous time and still has few states.

**Why not an optimal multi-robot planner such as Conflict-Based Search?** It needs one place that knows every robot's goal,
and its worst case grows exponentially with the number of conflicts. That contradicts decentralization.
