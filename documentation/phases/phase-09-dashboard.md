# Phase 9: Dashboard and Operator Controls

## 1. What this phase delivers

A web page that shows the fleet live, explains its decisions and lets an operator create disturbances. It observes and
**never coordinates**.

## 2. Three separate programs

    robots (one process each)  --UDP-->  gateway  --WebSocket-->  browser
           ^                                |
           '---- simulated warehouse <------'   requests such as "block these cells"

- **Robots** talk to each other directly. They send the gateway a copy, plus a report twice a second.
- **Simulated warehouse** plays the robot bodies, loads and people. With real robots it does not exist.
- **Gateway** builds the picture and passes on requests.

`test_fleet_works_without_the_gateway` runs the warehouse and robots with no gateway at all, and jobs still get delivered.

**What the gateway may send to robots.** Only an emergency stop and restricted zones. These say where robots may be, never
what they should do. Robots repeat the newest version to each other, so it also reaches a robot that the gateway cannot.

## 3. Said and true are kept apart

The panels show what robots *say*. Robots are drawn where they really are, and the layer *Estimates* adds where they believe to be. Collision counts, distance and energy come from the simulator, which knows the *truth*. The
difference between both positions is shown as the digital-twin error. With real robots there is no truth feed, so those
values are missing instead of invented.

## 4. What is on the page

| Area | Content |
|---|---|
| Top | Run state, start, pause, new run with method, add robot and jobs, network, emergency stop |
| Left | Robots with state, battery and job; details, break down and radio of the selected one |
| Middle | 3D warehouse with racks, robots, loads and people. Views: overview, follow a robot, top. A 2D map is also there, and is used by itself if the browser has no WebGL |
| Right | Decisions with reasons, alerts, jobs |
| Bottom | Tools (block cells, restrict zone, add job, add person, dead zone) and layers (congestion, collision zones, paths, estimates) |
| Analytics | Metrics, charts and table, opened from the key figures |

The goods in the racks are decoration, except the loads of waiting jobs on the top level. Robots, loads, people, blocked cells and zones show the data of the running system.

Controls: add robot, add jobs, place a person, block cells, restrict a zone, dead zone, packet loss, split the network, break
down and repair a robot. Switching the method starts a new run, because the methods' right-of-way states are not compatible.

## 5. File by file

| File | Purpose and details |
|---|---|
| `backend/gateway/app.py` | Web server, WebSocket at 10 Hz, requests. Refuses requests that come from other websites. `--robot NAME=HOST:PORT` watches robots outside the simulator |
| `backend/gateway/observer.py` | `FleetView`: robots' messages, truth feed, heatmap, history, metrics |
| `backend/gateway/__init__.py` | Package description only |
| `backend/simulation/session.py` | The simulated warehouse as a service with a control port. Refuses what cannot be: jobs in racks, blocked cells or parking bays, people without a way, and anything that would appear inside the braking distance of a moving robot |
| `backend/simulation/server.py` (changed) | Failures stop the robot's process; repair starts a new one |
| `backend/agents/site_rules.py` | Emergency stop and restricted zones, spread by the robots |
| `backend/agents/node.py` (changed) | Reports for observers |
| `backend/communication/codec.py` (changed) | RULES and REPORT message types |
| `backend/main.py` (changed) | `warehouse` and `dashboard` commands |
| `frontend/src/api.ts` | Types, WebSocket with reconnect, requests |
| `frontend/src/look.ts` | Colours and labels of states |
| `frontend/src/App.tsx`, `main.tsx`, `styles.css` | Page layout, start, light and dark mode |
| `frontend/src/components/TopBar.tsx` | Run controls and emergency stop |
| `frontend/src/components/FleetPanel.tsx` | Robot list |
| `frontend/src/tools.ts` | State of the tools and layers, shared by the 3D view and the 2D map |
| `frontend/src/components/WarehouseMap.tsx` | 2D map |
| `frontend/src/components/Toolbar.tsx` | Tools, layers and choice of view |
| `frontend/src/components/Kpis.tsx` | Key figures |
| `frontend/src/components/Popover.tsx`, `icons.tsx`, `Loading.tsx` | Small menus, drawn icons, waiting and fallback screens |
| `frontend/src/scene/Scene3D.tsx` | 3D canvas, the three cameras, clicks on the floor |
| `frontend/src/scene/frame.ts` | Map to 3D coordinates, colours, smooth motion between snapshots |
| `frontend/src/scene/Warehouse.tsx`, `Building.tsx`, `Racks.tsx`, `Stations.tsx`, `Lighting.tsx` | Hall, racks with goods, bays and chargers, lights |
| `frontend/src/scene/shelf.ts` | Where the load of a job stands: shelf, dock or conveyor, never the lane |
| `frontend/src/scene/textures.ts` | Surfaces drawn by code, so that no image is loaded |
| `frontend/src/scene/Fleet.tsx`, `RobotModel.tsx`, `Person.tsx` | Robots with loads, people |
| `frontend/src/scene/Overlays.tsx`, `Paths.tsx`, `labels.ts` | Floor layers, path ribbons, name labels |
| `frontend/src/components/SidePanel.tsx` | Decisions, alerts, jobs |
| `frontend/src/components/Analytics.tsx` | Metrics, charts and table |
| `frontend/index.html`, `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig.json` | Build setup |
| `tests/test_operator.py` | Stop, zones, all requests end to end, foreign websites, missing gateway or warehouse |

## 6. Problems found and fixed

| Problem | Fix |
|---|---|
| With separate processes, robots repeatedly lost each other after a slow start | The delay baseline now uses only the last 10 to 20 s. Slow clock drift on real robots would have caused the same fault |
| Waiting loads were drawn on stands in the lane and hidden when a loaded robot came. It looked like a collision (reported by the user) | They now stand on the shelf beside the lane, or outside the bay, and slide onto the robot |
| A robot behind on sensor frames rejected fresh packets as coming from the future | It reads the radio only once it has caught up |
| People walked through racks between two points (reported by the user) | They find their way around, and the preview shows this way before the second click |
| People also passed through each other, obstacles and could step in front of a robot that was unable to stop | They wait, go around, and let approaching robots pass (E9.3) |
| An obstacle could appear 1 m in front of a robot at full speed, which made contact unavoidable | Refused with a message that names the robot (E9.4) |
| Robots were drawn where they *believed* to be, up to some 8 cm off, so they seemed to scrape racks | Drawn at the true position |
| Loads were drawn 0.8 m long, longer than the robot's circle of 0.35 m, and could cut into racks and people | Drawn to fit the circle |
| Racks hid the robot in the follow view | The camera rises when a rack is in the way |

**The robots' own software was not changed by this.** The evaluation contains no people, and a repeated trial gave identical metrics (E9.5).

## 7. How it was checked

Automated tests cover the server. The page was also driven in Chrome by a script: the main controls were used once in the 3D view,
without console errors or requests to other hosts. It ran at 60 frames per second on the development Mac, and at about 30 when the
computer was busy. In Safari it was opened, but its controls were not tested there one by one.

## 8. Known limits

- Name labels overlap when robots crowd together.
- The 3D libraries (three, @react-three/fiber, @react-three/drei) add about 1 MB to the page. Robots do not need them.
- **There is no login.** The server therefore listens on this computer only, unless told otherwise.
- The emergency stop is a software feature, not a certified safety function.
- The central planner B1 is not offered here; it exists only in the experiments.

## 9. How to run

```bash
cd frontend && npm ci && npm run build && cd ..
python -m backend.main dashboard          # then open http://127.0.0.1:8000
python -m backend.main dashboard --host 0.0.0.0 --port 80   # for other devices on a trusted network
```
