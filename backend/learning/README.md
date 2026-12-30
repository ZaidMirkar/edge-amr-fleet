# Learning: an optional policy

## The idea

A handful of weights that shift priorities according to the situation, for example when many robots are waiting. A search tries weights in simulation. The policy may change *who goes first*, but never the safety rules. It is **off** by default.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), section 14.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from dataclasses import replace
>>> from backend.core.config import load_config
>>> from backend.learning.policy import Situation, rank_bonus
>>> crowded = Situation(queue=3, nearby=4, remaining=20)
>>> rank_bonus(load_config().learning, crowded)    # all weights are zero
0.0
>>> rank_bonus(replace(load_config().learning, rank_queue=2.0), crowded)
6.0
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_learning.py` | The learned policy cannot change safety. Takes a minute or two |
| `python -m experiments.learn --help` | Training and testing. A complete training takes hours |

## Files

| File | Purpose |
|---|---|
| `policy.py` | What the policy sees and what it may change |

## Think about it

1. Training always finds weights that look better on the training seeds. Why is that no proof?
2. Why can this policy not cause a collision?
3. The training is in `../../experiments/learn.py`. How many simulated shifts does one generation need?
