# Environment: the warehouse

## The idea

Builds the floor plan from a few numbers (how many racks, how wide the lanes) and sorts it into aisles, crossings, lanes and bays. It also contains the people who walk through the simulated hall.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), sections 2 and 15.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.core.config import load_config
>>> from backend.core.types import Cell
>>> from backend.environment.layout import WarehouseLayout
>>> from backend.environment.people import find_way
>>> hall = WarehouseLayout(load_config("configs/layouts/small.yaml").warehouse)
>>> hall.blocked.shape    # width and height in cells
(15, 11)
>>> way = find_way(hall.blocked, Cell(4, 4), Cell(7, 4))    # next aisle, but around the racks
>>> len(way) > 3
True
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m backend.main layout` | The default hall, drawn with letters |
| `python -m backend.main --config configs/layouts/small.yaml layout` | Another hall |
| `python -m pytest tests/test_environment.py tests/test_people.py` | All layouts, and people who never walk through racks |

## Files

| File | Purpose |
|---|---|
| `layout.py` | Floor plan, zones, stations |
| `obstacles.py` | Moving obstacles on fixed routes |
| `people.py` | People who go around things and let robots pass |

## Think about it

1. Print a hall with `print(hall.ascii())`. Which cells are crossings?
2. Make your own hall. The settings are explained in [`configs/`](../../configs/README.md).
3. Why must a person look at a robot's *braking distance* and not only at its position?
