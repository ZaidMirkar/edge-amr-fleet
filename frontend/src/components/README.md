# Components: the panels

| File | Shows |
|---|---|
| `TopBar.tsx` | State of the run, method, emergency stop, new run |
| `Kpis.tsx` | The most important figures |
| `Toolbar.tsx` | Views, tools and layers |
| `FleetPanel.tsx` | List of robots |
| `SidePanel.tsx` | The selected robot and the reasons for its decisions |
| `Analytics.tsx` | All figures, charts and the table |
| `WarehouseMap.tsx` | The hall as a 2D map, also for computers without 3D |
| `Popover.tsx`, `Loading.tsx`, `icons.tsx` | Small parts used by the others |

Each component receives the newest snapshot and draws it. None keeps its own copy of the fleet's state, so two panels can never disagree.

**Try it:** run `npm run dev` in `frontend/`, change a label in `Kpis.tsx` and save. The page changes at once.
