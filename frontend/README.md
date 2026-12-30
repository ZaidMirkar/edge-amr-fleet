# Dashboard

React, TypeScript, three.js and Tailwind. Shows the fleet in 3D (or on a 2D map without WebGL), explains the robots' decisions and
offers the operator's tools. It loads nothing from the internet: all textures, signs and icons are drawn by the code.

## How to run

In the folder `frontend`. Node.js 20.19 or newer in version 20, otherwise 22.12 or newer. `./setup.sh` or `setup.bat` in the main folder has
already done the first two steps.

```bash
npm ci            # installs the packages
npm run build     # the gateway serves dist/ at http://127.0.0.1:8000
npm run check     # types only
npm run dev       # live reload; start `python -m backend.main dashboard` first
```

`GATEWAY=http://127.0.0.1:8001 npm run dev` uses a gateway on another port. In the Windows Command Prompt:
`set "GATEWAY=http://127.0.0.1:8001" && npm run dev`.

> **There is no login.** Whoever can open the page can control the simulated warehouse and press the emergency stop.

## Structure of `src/`

| File | Content |
|---|---|
| `main.tsx`, `App.tsx`, `styles.css` | Start, page layout, colours |
| `api.ts` | Types of all messages, live connection, commands |
| `tools.ts` | Map tools and layers, shared by the 3D and 2D view |
| `look.ts` | Colour, symbol and words for each robot state |
| `components/TopBar`, `Kpis`, `Toolbar`, `FleetPanel`, `SidePanel`, `Analytics` | The panels |
| `components/WarehouseMap` | 2D map |
| `components/Popover`, `Loading`, `icons` | Small parts |
| `scene/Scene3D` | Canvas, camera, pointer |
| `scene/Warehouse`, `Building`, `Racks`, `Stations`, `Lighting`, `textures` | Everything that never moves, generated from the [layout](../configs/README.md) |
| `scene/Fleet`, `RobotModel` | Robots and their loads |
| `scene/Person` | Walking people |
| `scene/Overlays`, `Paths`, `labels` | Routes, conflicts, zones, obstacles, jobs, name tags |
| `scene/shelf` | Where the load of a job stands |
| `scene/frame` | Map to scene coordinates, smooth motion between snapshots |

## What is drawn where

Robots are drawn where the simulator says they **really** are, so a robot that is unsure of its position does not seem to touch a
rack. The layer *Estimates* shows where each robot *believes* it is. With real robots nobody knows the truth, and the estimate is
drawn. Everything drawn of a robot and its load stays inside the 0.35 m circle that the simulator uses for contacts.
