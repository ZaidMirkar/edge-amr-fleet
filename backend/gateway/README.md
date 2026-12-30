# Gateway: the window for people

## The idea

Listens to the robots and passes on what it hears to the web page. It is an observer: if it stops, the robots continue. The only orders it can give are those of an operator, such as the emergency stop.

## Files

| File | Purpose |
|---|---|
| `app.py` | Web server: pages, live data, operator actions |
| `observer.py` | Collects the robots' messages into one picture |

## Think about it

1. Which test proves that the fleet works without the gateway?
2. There is no login. What would you have to add before using it outside a trusted network?
