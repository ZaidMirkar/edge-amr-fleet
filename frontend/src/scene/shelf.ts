import type { Layout, XY } from "../api";
import { toWorld } from "./frame";

/** Where a job's load waits or ends up. Never in a lane, because robots drive there. */
export interface Spot { at: [number, number, number]; kind: "shelf" | "dock" }

/** Underside of pallets on the racks' top level. */
export const TOP_SHELF = 1.55;
const DOCK_HEIGHT = 0.362, CONVEYOR_HEIGHT = 0.53;
const OUTSIDE = 0.95; // metres from the middle of a bay, beyond the lane

const racks = new WeakMap<Layout, Set<string>>();

function rackAt(layout: Layout, x: number, y: number): boolean {
  let cells = racks.get(layout);
  if (!cells) racks.set(layout, cells = new Set(layout.racks.map((c) => c.join())));
  return cells.has(`${x},${y}`);
}

/** The rack place that serves an aisle cell. The sides alternate, so that half of the top level
 * is left for goods that are only decoration. */
function shelfFor(layout: Layout, [x, y]: XY): XY | null {
  if (rackAt(layout, x, y)) return null;
  const first = (x + y) % 2 ? 1 : -1;
  // A single rack cell between two bays is a divider, not a shelf.
  const side = [first, -first].find((d) => rackAt(layout, x + d, y)
    && (rackAt(layout, x + d, y + 1) || rackAt(layout, x + d, y - 1)));
  return side === undefined ? null : [x + side, y];
}

/** True if a load of a job may stand here, so no decoration may. */
export const isJobShelf = (layout: Layout, x: number, y: number): boolean =>
  [x - 1, x + 1].some((aisle) => {
    const shelf = shelfFor(layout, [aisle, y]);
    return shelf !== null && shelf[0] === x;
  });

/** Null for places in the open, where only the floor marking shows the job. */
export function spotFor(layout: Layout, cell: XY): Spot | null {
  const shelf = shelfFor(layout, cell);
  if (shelf) return { at: toWorld(layout, shelf[0] + 0.5, shelf[1] + 0.5, TOP_SHELF), kind: "shelf" };
  const [x, y] = cell;
  if (y !== 0 && y !== layout.height - 1) return null;
  const [out, height] = y === 0 ? [-OUTSIDE, CONVEYOR_HEIGHT] : [OUTSIDE, DOCK_HEIGHT];
  return { at: toWorld(layout, x + 0.5, y + 0.5 + out, height), kind: "dock" };
}
