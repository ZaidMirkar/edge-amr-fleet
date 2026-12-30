# Deadlock detection: waiting in a circle

## The idea

R01 waits for R02, R02 for R03 and R03 for R01: nobody will ever move. Each robot publishes whom it waits for. Everyone draws the same graph, finds the circle and picks the same robot to back away, without a vote.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), section 9.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.deadlock_detection.wait_graph import choose_victim, find_cycle
>>> circle = find_cycle({"R01": ["R02"], "R02": ["R03"], "R03": ["R01"]}, "R01")
>>> circle
['R01', 'R02', 'R03']
>>> choose_victim(circle, {"R01": 50, "R02": 20, "R03": 90}, unable=[])
'R02'
>>> choose_victim(circle, {"R01": 50, "R02": 20, "R03": 90}, unable=["R02"])
'R01'
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_right_of_way.py -k "cycle or deadlock or victim"` | Finding circles and choosing who backs away |

## Files

| File | Purpose |
|---|---|
| `wait_graph.py` | Finds circles, chooses who gives way, ignores circles shorter than 1 s |

## Think about it

1. Why must a circle exist for a second before anybody reacts?
2. What would happen if each robot chose the victim at random?
3. Where does the victim drive to? See `_nearest_refuge` in `../agents/navigator.py`.
