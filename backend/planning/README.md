# Planning: finding the way

## The idea

Three planners, each for another question. **A\*** finds the cheapest way on an empty floor. **D\* Lite** repairs an earlier search when a cell gets blocked. **SIPP** plans in space *and time*, so it can wait for another robot or drive around it.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), sections 6 and 7.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.core.config import load_config
>>> from backend.core.types import Cell
>>> from backend.environment.layout import WarehouseLayout
>>> from backend.planning.costs import NORTH, CostModel, LaneRules
>>> from backend.planning.reservations import ReservationTable
>>> from backend.planning.sipp import sipp
>>> cfg = load_config()
>>> hall = WarehouseLayout(cfg.warehouse)
>>> model = CostModel(hall, cfg.planning, LaneRules(hall))
>>> table = ReservationTable()
>>> table.add(Cell(4, 6), 2.0, 6.0, "R02")    # R02 needs this cell from second 2 to 6
>>> plan = sipp(model, table, Cell(4, 2), Cell(4, 11), t0=0.0, heading=NORTH)
>>> plan.enter[4]    # so we enter it at second 6
6.0
>>> table.add(Cell(4, 6), 6.0, 60.0, "R03")    # now it is taken for a minute
>>> plan = sipp(model, table, Cell(4, 2), Cell(4, 11), t0=0.0, heading=NORTH)
>>> Cell(4, 6) in plan.cells    # driving around is faster than waiting
False
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_planning.py` | Each planner is compared with a slow but simple reference |
| `python -m experiments.planner_speed` | How long a plan takes on your computer |

## Files

| File | Purpose |
|---|---|
| `costs.py` | How long driving, turning and crowded zones take |
| `astar.py` | A* |
| `dstar_lite.py` | D* Lite |
| `reservations.py` | Who will be in which cell and when |
| `sipp.py` | Safe Interval Path Planning |
| `fields.py` | Travel times from every cell to one goal, for bids |

## Think about it

1. How long must R02 stay in the cell before driving around becomes faster than waiting? Try some end times.
2. Why does the search state contain the heading?
3. Two planners search from the start, one from the goal. Why?
