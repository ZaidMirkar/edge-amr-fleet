# Scene: the 3D hall

One unit is one metre. The map's x is the scene's x, the map's y points away from the viewer (−z), and height is y.

| File | Draws |
|---|---|
| `Scene3D.tsx` | Camera, clicks, the three views |
| `Warehouse.tsx` | Everything that never moves: `Building.tsx`, `Racks.tsx`, `Stations.tsx` |
| `Fleet.tsx`, `RobotModel.tsx` | Robots and loads |
| `Person.tsx` | People |
| `Overlays.tsx`, `Paths.tsx` | Routes, conflicts, zones, obstacles |
| `Lighting.tsx`, `textures.ts`, `labels.ts` | Light, surfaces, writing. All drawn by code, no image files |
| `shelf.ts` | Where the load of a job stands |
| `frame.ts` | Coordinates, and smooth motion between two snapshots |

**How to run:** `npm run dev` in `frontend` (see [Dashboard](../../README.md)). Change a colour in `Racks.tsx` and save: the hall changes at once.

**Why it is fast:** racks and robots consist of a few shapes that are drawn many times in one call (*instancing*), and the fixed parts are built only
once.

**Rule:** nothing may be drawn where the simulator says there is nothing. A robot and its load stay inside the 0.35 m circle that is used for
contacts. Otherwise a load would seem to pass through a rack although nothing touched.
