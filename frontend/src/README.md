# How the Web Page Works

## The idea

The page keeps one connection (WebSocket) to the gateway. Ten times a second a **snapshot** of the fleet arrives. React draws the panels from
it, three.js the hall. Between two snapshots the scene moves smoothly from the old to the new position. The page never calculates what
robots do. It shows what they report.

```text
gateway ──snapshot──► api.ts ──► App.tsx ──► components/   panels
                                        └──► scene/        3D hall
        ◄──command─── api.ts ◄── tools.ts ◄── click on the floor
```

| File | Purpose |
|---|---|
| `main.tsx` | Start |
| `App.tsx` | Which panel is where, what is selected |
| `api.ts` | Types of all messages, connection, commands |
| `tools.ts` | Tools such as *block a cell*, and the layers that can be switched on |
| `look.ts` | Colour, symbol and words for each robot state |
| `styles.css` | Colours and basic styles |

Folders: [components](components/README.md), [scene](scene/README.md).

**How to run:** `npm run dev` in `frontend`, while `python -m backend.main dashboard` runs in a second terminal. `npm run check` finds type
errors. More: [Dashboard](../README.md).

## Think about it

1. Why does the page not simply ask for the state once a second?
2. Follow one click with the obstacle tool from `tools.ts` to the robot that brakes. Which programs are involved?
