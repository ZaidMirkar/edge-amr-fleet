import { useMemo, useState } from "react";
import type { Layout, Send, Snapshot, XY } from "./api";

export const TOOLS = {
  select: "Select", block: "Block cells", zone: "Restrict zone", job: "Add job",
  person: "Add person", dead: "Radio dead zone",
} as const;
export type Tool = keyof typeof TOOLS;
export const HINTS: Record<Tool, string> = {
  select: "Click a robot to see its details.",
  block: "Drag over cells to put an obstacle there. Robots find out with their own sensors.",
  zone: "Drag over cells that robots must not enter. The rule is sent to the robots.",
  job: "Click the pickup, then the drop.",
  person: "Click two points. A person walks between them, around racks and obstacles.",
  dead: "Drag over an area without radio reception.",
};
export const LAYERS = {
  heat: "Congestion", risk: "Collision zones", paths: "Paths", twin: "Estimates",
};
export type Layer = keyof typeof LAYERS;
export type Layers = Record<Layer, boolean>;

/** Smallest and largest cell of a dragged rectangle: x0, y0, x1, y1 (inclusive). */
export function box(a: XY, b: XY): [number, number, number, number] {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
}

export interface Tools {
  tool: Tool; setTool: (t: Tool) => void;
  layers: Layers; toggle: (layer: Layer) => void;
  /** First cell of an unfinished drag or two-click action, and the cell under the pointer. */
  from: XY | null; over: XY | null;
  /** Whether the current tool draws a rectangle by dragging. */
  dragging: boolean;
  /** The way on the floor between two clicked points, or null if there is none. */
  way: XY[] | null;
  /** Pointer events on the floor, in cells. "select" is handled by the view itself. */
  press: (cell: XY) => void; move: (cell: XY) => void; release: (cell: XY) => void;
  cancel: () => void; clear: () => void;
}

/** The cell itself, or the closest one without a rack or an obstacle. Same rule and same order as
 * ``nearest_free`` in the simulator. */
function beside(layout: Layout, closed: Set<string>, [x, y]: XY): XY {
  let best: XY = [x, y], least = closed.has(best.join()) ? Infinity : 0;
  for (let i = 0; least > 0 && i < layout.width; i++) {
    for (let j = 0; j < layout.height; j++) {
      const d = Math.hypot(i - x, j - y);
      if (d < least && !closed.has(`${i},${j}`)) { best = [i, j]; least = d; }
    }
  }
  return best;
}

/** Shortest way from cell to cell. A preview only: people and robots plan for themselves. */
function wayBetween(layout: Layout, closed: Set<string>, from: XY, to: XY): XY[] | null {
  const came = new Map<string, XY | null>([[from.join(), null]]), queue: XY[] = [from];
  for (let i = 0; i < queue.length; i++) {
    const cell = queue[i]!;
    if (cell[0] === to[0] && cell[1] === to[1]) {
      const way: XY[] = [];
      for (let c: XY | null = cell; c; c = came.get(c.join()) ?? null) way.push(c);
      return way.reverse();
    }
    for (const [dx, dy] of [[1, 0], [0, 1], [-1, 0], [0, -1]] as const) {
      const next: XY = [cell[0] + dx, cell[1] + dy], key = next.join();
      if (next[0] < 0 || next[1] < 0 || next[0] >= layout.width || next[1] >= layout.height
        || closed.has(key) || came.has(key)) continue;
      came.set(key, cell);
      queue.push(next);
    }
  }
  return null;
}

/** The operator's map tools, shared by the 2D and the 3D view. */
export function useTools(layout: Layout | null, snap: Snapshot | null, send: Send): Tools {
  const [tool, setToolState] = useState<Tool>("select");
  const [layers, setLayers] = useState<Layers>({ heat: false, risk: true, paths: true, twin: false });
  const [from, setFrom] = useState<XY | null>(null);
  const [over, setOver] = useState<XY | null>(null);
  const racks = useMemo(() => new Set(layout?.racks.map(([x, y]) => `${x},${y}`)), [layout]);
  const dragging = tool === "block" || tool === "zone" || tool === "dead";

  const blocked = JSON.stringify(snap?.blocked ?? []);
  const way = useMemo(() => {
    if (!layout || !from || !over || dragging) return null;
    const closed = new Set([...racks, ...(JSON.parse(blocked) as XY[]).map((c) => c.join())]);
    // For a person, a click on a rack means the floor beside it. Jobs need the exact lane cell.
    const [a, b] = tool === "person"
      ? [beside(layout, closed, from), beside(layout, closed, over)] : [from, over];
    return closed.has(a.join()) || closed.has(b.join()) ? null : wayBetween(layout, closed, a, b);
  }, [layout, racks, blocked, tool, from, over, dragging]);

  const finish = (start: XY, end: XY) => {
    if (!snap) return;
    const [x0, y0, x1, y1] = box(start, end);
    const cells: XY[] = [];
    for (let x = x0; x <= x1; x++) {
      for (let y = y0; y <= y1; y++) if (!racks.has(`${x},${y}`)) cells.push([x, y]);
    }
    if (tool === "block" && cells.length) void send("block", { cells });
    if (tool === "zone" && cells.length) {
      const used = Object.keys(snap.rules.zones);
      let n = 1;
      while (used.includes(`Z${n}`)) n++;
      void send("zone", { name: `Z${n}`, cells });
    }
    if (tool === "dead") {
      const used = Object.keys(snap.dead_zones);
      let n = 1;
      while (used.includes(`D${n}`)) n++;
      void send("network", {
        action: "add_dead_zone", name: `D${n}`, x0, y0, x1: x1 + 1, y1: y1 + 1,
      });
    }
  };
  return {
    tool, layers, from, over, dragging, way,
    setTool: (t) => { setToolState(t); setFrom(null); },
    toggle: (k) => setLayers((old) => ({ ...old, [k]: !old[k] })),
    press: (cell) => {
      if (tool === "select") return;
      setOver(cell);
      if (dragging || !from) { setFrom(cell); return; }
      setFrom(null);
      if (tool === "job") void send("add_task", { pickup: from, drop: cell });
      else void send("obstacle", { path: [from, cell] });
    },
    move: (cell) => { if (cell[0] !== over?.[0] || cell[1] !== over[1]) setOver(cell); },
    release: (cell) => {
      if (!dragging || !from) return;
      setFrom(null);
      finish(from, cell);
    },
    cancel: () => { if (dragging) setFrom(null); },
    clear: () => {
      if (!snap) return;
      void send("unblock");
      void send("remove_obstacle");
      for (const name of Object.keys(snap.rules.zones)) void send("zone", { name });
      for (const name of Object.keys(snap.dead_zones)) {
        void send("network", { action: "remove_dead_zone", name });
      }
    },
  };
}
