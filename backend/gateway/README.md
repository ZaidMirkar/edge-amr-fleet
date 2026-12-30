# Gateway: the window for people

## The idea

Listens to the robots and passes on what it hears to the web page. It is an observer: if it stops, the robots continue. The only orders it can give are those of an operator, such as the emergency stop.

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m backend.main dashboard` | Warehouse and gateway together. Open <http://127.0.0.1:8000> |
| `python -m pytest tests/test_operator.py` | Emergency stop, zones, wrong input, the whole way from click to robot. Takes a minute or two |

To see that the gateway only observes, start the two programs separately, each in its own terminal:

```bash
python -m backend.main warehouse --robots 3 --port 9750
python -m backend.gateway.app --control 9750 --port 8001     # open http://127.0.0.1:8001
```

Stop the second one with Ctrl+C. The robots in the first terminal continue. Start it again, and the page is back.

> **There is no login.** Whoever can open the page can press the emergency stop. By default only your own computer can. Use
> `--host 0.0.0.0` only in a network that you trust.

## Files

| File | Purpose |
|---|---|
| `app.py` | Web server: pages, live data, operator actions |
| `observer.py` | Collects the robots' messages into one picture |

## Think about it

1. Which test proves that the fleet works without the gateway?
2. There is no login. What would you have to add before using it outside a trusted network?
