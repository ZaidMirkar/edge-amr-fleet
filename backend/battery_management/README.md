# Battery management: can I afford this job?

## The idea

Before a robot bids, it estimates the energy for the job *and* for the way to a charger afterwards. It bids only if 12% would still be left. The estimate is deliberately a little too high.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), section 12.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.battery_management.energy import EnergyModel
>>> from backend.core.config import load_config
>>> energy = EnergyModel(load_config())
>>> round(energy.trip(300, payload=50), 1)    # five minutes with 50 kg, in Wh
10.1
>>> energy.can_afford(soc=0.5, needed=10.1, reserve=0.12)
True
>>> energy.can_afford(soc=0.25, needed=10.1, reserve=0.12)
False
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_tasks.py -k "energy or charg or battery"` | Energy estimates and charging |

## Files

| File | Purpose |
|---|---|
| `energy.py` | Energy for a trip and the test above |

## Think about it

1. At which charge level does the answer change? Calculate first, then try.
2. The battery holds only 60 Wh, much less than on a real robot. Why was it chosen that way?
3. When to charge is decided in `../agents/mission.py`. Find the four thresholds.
