# Task allocation: an auction without an auctioneer

## The idea

Each robot publishes how soon it could deliver a job. A robot takes a job if it hears no better offer. If two robots take the same job while they cannot hear each other, a fixed rule decides when they meet again. The rule gives the same answer in any order.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), section 11.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from dataclasses import replace
>>> from backend.core.types import Cell
>>> from backend.task_allocation.tasks import Status, Task, merge
>>> job = Task("T1", Cell(5, 5), Cell(8, 0), mass=10, released=0, deadline=300)
>>> one = replace(job, status=Status.ASSIGNED, owner="R01", bid=30.0)
>>> two = replace(job, status=Status.ASSIGNED, owner="R02", bid=25.0)
>>> merge(one, two) == merge(two, one)
True
>>> merge(one, two).owner
'R02'
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_tasks.py` | Auction, records, failures and whole fleets. Takes a few minutes |

## Files

| File | Purpose |
|---|---|
| `tasks.py` | Job records and the rule for merging two versions |
| `auction.py` | Which job to claim, and the simple rule of the baseline |
| `source.py` | Announces new jobs, like an order system |

## Think about it

1. R01 has already loaded the job when it meets R02. Who keeps it? Try `replace(one, status=Status.CARRIED)`.
2. Why is each robot allowed to be wrong for a short time?
3. The auction looks at one job at a time. Find a case with two robots and two jobs in which that is not the best choice.
