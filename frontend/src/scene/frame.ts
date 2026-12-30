import { createContext, useContext } from "react";
import { standing } from "../api";
import type { Layout, Snapshot } from "../api";

/** Scene units are metres. The map's x is the scene's x, the map's y points to -z, height is y. The
 * middle of the map is the origin. A robot's ``theta`` is directly ``rotation.y``, for a model whose
 * front points along +x. */
export function toWorld(layout: Layout, x: number, y: number, height = 0): [number, number, number] {
  return [x - layout.width / 2, height, layout.height / 2 - y];
}
export function toMap(layout: Layout, worldX: number, worldZ: number): [number, number] {
  return [worldX + layout.width / 2, layout.height / 2 - worldZ];
}

export interface Pose { x: number; y: number; theta: number }
interface Sample { at: number; robots: Map<string, Pose>; people: Map<string, Pose> }

const DELAY = 0.16; // seconds shown in the past, so that there are two snapshots to blend between

/** Snapshots arrive ten times a second; the screen draws sixty. This blends between them. */
export class Motion {
  private samples: Sample[] = [];
  private run: number | undefined;

  push(snap: Snapshot, at = performance.now() / 1000) {
    if (snap.setup?.id !== this.run) { this.samples = []; this.run = snap.setup?.id; }
    const people = new Map<string, Pose>();
    const before = this.samples.at(-1)?.people;
    for (const [id, x, y] of snap.people) {
      const old = before?.get(id);
      const moved = old && Math.hypot(x - old.x, y - old.y) > 0.005;
      people.set(id, { x, y, theta: moved ? Math.atan2(y - old.y, x - old.x) : old?.theta ?? 0 });
    }
    this.samples.push({
      at, people, robots: new Map(snap.robots.map((r) => {
        const [x, y, theta] = standing(r);
        return [r.id, { x, y, theta }];
      })),
    });
    if (this.samples.length > 12) this.samples.shift();
  }

  robot(id: string): Pose | null { return this.blend("robots", id); }
  person(id: string): Pose | null { return this.blend("people", id); }

  private blend(kind: "robots" | "people", id: string): Pose | null {
    const when = performance.now() / 1000 - DELAY;
    let after = this.samples.findIndex((s) => s.at > when);
    if (after < 0) after = this.samples.length - 1;
    const b = this.samples[after], a = this.samples[Math.max(0, after - 1)];
    const q = b?.[kind].get(id), p = a?.[kind].get(id) ?? q;
    if (!a || !b || !p || !q) return null;
    const t = b.at > a.at ? Math.min(1, Math.max(0, (when - a.at) / (b.at - a.at))) : 1;
    const turn = Math.atan2(Math.sin(q.theta - p.theta), Math.cos(q.theta - p.theta));
    return { x: p.x + t * (q.x - p.x), y: p.y + t * (q.y - p.y), theta: p.theta + t * turn };
  }
}

/** For use inside ``useFrame``: read positions here instead of re-rendering React. */
export const MotionContext = createContext<Motion>(new Motion());
export const useMotion = () => useContext(MotionContext);

/** Role colours for the scene. Same meaning as the --blue, --orange ... CSS variables. */
export const ROLE_HEX = { blue: "#3b9dff", orange: "#ff7a33", aqua: "#12d6b0", idle: "#9aa4b2" };
export const CRITICAL = "#ff4d5e";
export const WARNING = "#ffc23d";
