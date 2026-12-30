import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import {
  BufferAttribute, BufferGeometry, Color, DoubleSide, DynamicDrawUsage, GreaterDepth, Mesh,
  MeshBasicMaterial, RepeatWrapping,
} from "three";
import type { Texture } from "three";
import { standing } from "../api";
import type { Robot } from "../api";
import { roleOf } from "../look";
import { ROLE_HEX, toWorld } from "./frame";
import type { FleetProps } from "./Fleet";
import { canvasTexture } from "./labels";

/** Height in metres and drawing order of everything that lies on the floor, from the bottom up.
 * None of it writes depth, so the order decides and nothing flickers. */
export const FLOOR = {
  heat: { y: 0.014, order: 1 }, dead: { y: 0.016, order: 2 }, zone: { y: 0.018, order: 3 },
  mark: { y: 0.02, order: 4 }, path: { y: 0.024, order: 5 }, goal: { y: 0.026, order: 6 },
  risk: { y: 0.028, order: 7 }, draw: { y: 0.032, order: 13 },
} as const;

/** Many textured quads, each with its own colour and opacity, in one draw call. The memory is
 * reserved once and overwritten when the data changes. */
export class Quads {
  readonly mesh: Mesh<BufferGeometry, MeshBasicMaterial>;
  private position; private uv; private color;
  private n = 0;
  private tint = new Color();

  constructor(private capacity: number, map: Texture | null, order: number) {
    const buffer = (size: number) =>
      new BufferAttribute(new Float32Array(capacity * 4 * size), size).setUsage(DynamicDrawUsage);
    this.position = buffer(3); this.uv = buffer(2); this.color = buffer(4);
    const index = new Uint32Array(capacity * 6);
    for (let i = 0; i < capacity; i++) {
      index.set([0, 1, 2, 0, 2, 3].map((k) => 4 * i + k), 6 * i);
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute("position", this.position).setAttribute("uv", this.uv)
      .setAttribute("color", this.color).setIndex(new BufferAttribute(index, 1));
    this.mesh = new Mesh(geometry, new MeshBasicMaterial({
      map, vertexColors: true, transparent: true, depthWrite: false, side: DoubleSide,
      toneMapped: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4,
    }));
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = order;
  }

  clear() { this.n = 0; }

  /** Four corners as x, y, z and their texture coordinates. ``a0`` is the opacity of the first and
   * the last corner, ``a1`` of the two between them. */
  add(corners: number[], uv: number[], color: string, a0 = 1, a1 = a0) {
    if (this.n >= this.capacity) return;
    const { r, g, b } = this.tint.set(color);
    this.position.array.set(corners, this.n * 12);
    this.uv.array.set(uv, this.n * 8);
    this.color.array.set([r, g, b, a0, r, g, b, a1, r, g, b, a1, r, g, b, a0], this.n * 16);
    this.n++;
  }

  /** Square on the floor around a point. */
  square(x: number, y: number, z: number, size: number, color: string, alpha = 1) {
    this.rect(x - size / 2, z - size / 2, x + size / 2, z + size / 2, y, color, alpha, 1, 1);
  }

  /** Rectangle on the floor. The texture repeats ``u`` and ``v`` times. */
  rect(x0: number, z0: number, x1: number, z1: number, y: number, color: string, alpha: number,
    u: number, v: number) {
    this.add([x0, y, z0, x1, y, z0, x1, y, z1, x0, y, z1], [0, v, u, v, u, 0, 0, 0], color, alpha);
  }

  finish() {
    this.position.needsUpdate = this.uv.needsUpdate = this.color.needsUpdate = true;
    this.mesh.geometry.setDrawRange(0, this.n * 6);
    this.mesh.visible = this.n > 0;
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.mesh.material.map?.dispose();
    this.mesh.material.dispose();
  }
}

/** Quads that live as long as the component. */
export function useQuads(capacity: number, order: number, texture?: () => Texture): Quads {
  // The texture is only drawn once, whatever function is passed later.
  const quads = useMemo(() => new Quads(capacity, texture?.() ?? null, order), [capacity, order]);
  useEffect(() => () => quads.dispose(), [quads]);
  return quads;
}

/** A band with soft edges and an arrow head that shows the direction. */
const ribbonTexture = () => {
  const texture = canvasTexture(128, 64, (ctx) => {
    ctx.fillStyle = "rgba(255,255,255,0.34)";
    ctx.fillRect(0, 9, 128, 46);
    ctx.strokeStyle = "rgba(255,255,255,1)";
    ctx.lineWidth = 15;
    ctx.beginPath();
    ctx.moveTo(48, 9); ctx.lineTo(76, 32); ctx.lineTo(48, 55);
    ctx.stroke();
    ctx.clearRect(0, 0, 128, 8);
    ctx.clearRect(0, 56, 128, 8);
  });
  texture.wrapS = RepeatWrapping;
  texture.anisotropy = 8;
  return texture;
};

const goalTexture = () => canvasTexture(128, 128, (ctx) => {
  ctx.strokeStyle = ctx.fillStyle = "#ffffff";
  ctx.globalAlpha = 0.16;
  ctx.beginPath(); ctx.roundRect(14, 14, 100, 100, 18); ctx.fill();
  ctx.globalAlpha = 1;
  ctx.lineWidth = 8;
  ctx.setLineDash([40, 45]); // corners only
  ctx.lineDashOffset = 20;
  ctx.strokeRect(14, 14, 100, 100);
  ctx.setLineDash([]);
  ctx.beginPath(); ctx.arc(64, 64, 22, 0, 7); ctx.stroke();
  ctx.beginPath(); ctx.arc(64, 64, 8, 0, 7); ctx.fill();
});

type Point = [x: number, y: number];

/** The planned way from where the robot is now, through the middles of the cells. */
export function route(robot: Robot): Point[] {
  const [x0, y0] = standing(robot);
  const middles = robot.path.map(([x, y]): Point => [x + 0.5, y + 0.5]);
  // The first cells are the ones the robot is just leaving. Continue from the closest stretch.
  let next = 0, best = Infinity;
  for (let i = 0; i < Math.min(4, middles.length); i++) {
    const [ax, ay] = middles[i]!, [bx, by] = middles[i + 1] ?? middles[i]!;
    const length = (bx - ax) ** 2 + (by - ay) ** 2;
    const t = length ? ((x0 - ax) * (bx - ax) + (y0 - ay) * (by - ay)) / length : 0;
    const k = Math.min(1, Math.max(0, t));
    const d = Math.hypot(ax + k * (bx - ax) - x0, ay + k * (by - ay) - y0);
    if (d < best - 0.01) { best = d; next = t > 0 ? i + 1 : i; }
  }
  return [[x0, y0], ...middles.slice(next)
    .filter(([x, y], i) => i > 0 || Math.hypot(x - x0, y - y0) > 0.05)];
}

/** Replaces sharp corners by short curves. */
function rounded(points: Point[], radius = 0.32): Point[] {
  const out: Point[] = [points[0]!];
  for (let i = 1; i < points.length - 1; i++) {
    const [ax, ay] = points[i - 1]!, [bx, by] = points[i]!, [cx, cy] = points[i + 1]!;
    const before = Math.hypot(bx - ax, by - ay), after = Math.hypot(cx - bx, cy - by);
    const bend = Math.abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx));
    if (bend < 0.02 * before * after) { out.push([bx, by]); continue; }
    const p = Math.min(radius, before / 2) / before, q = Math.min(radius, after / 2) / after;
    const sx = bx + p * (ax - bx), sy = by + p * (ay - by);
    const ex = bx + q * (cx - bx), ey = by + q * (cy - by);
    for (let k = 0; k <= 6; k++) {
      const t = k / 6, u = 1 - t;
      out.push([u * u * sx + 2 * u * t * bx + t * t * ex,
        u * u * sy + 2 * u * t * by + t * t * ey]);
    }
  }
  if (points.length > 1) out.push(points.at(-1)!);
  return out;
}

const TILE = 0.62; // metres from arrow to arrow

/** Planned paths as flowing ribbons with a marker at the goal. */
export default function Paths({ layout, snap, selected, tools }: FleetProps) {
  const ribbons = useQuads(6000, FLOOR.path.order, ribbonTexture);
  const goals = useQuads(64, FLOOR.goal.order, goalTexture);
  const hidden = useMemo(() => behind(ribbons.mesh), [ribbons]);
  useEffect(() => () => hidden.material.dispose(), [hidden]);
  /** Distance driven so far, so that the arrows do not jump when a path gets shorter. */
  const driven = useMemo(() => new Map<string, { x: number; y: number; d: number }>(), []);

  useEffect(() => {
    ribbons.clear();
    goals.clear();
    for (const robot of snap.robots) {
      const old = driven.get(robot.id) ?? { x: robot.x, y: robot.y, d: 0 };
      old.d = (old.d + Math.hypot(robot.x - old.x, robot.y - old.y)) % (TILE * 1000);
      old.x = robot.x; old.y = robot.y;
      driven.set(robot.id, old);
      const still = robot.state === "OFFLINE" || robot.failed || robot.parked;
      if (!tools.layers.paths || still) continue;
      const mine = robot.id === selected;
      const alpha = mine ? 1 : selected ? 0.2 : 0.8, color = ROLE_HEX[roleOf(robot)];
      const points = rounded(route(robot)).map(([x, y]) => toWorld(layout, x, y));
      addRibbon(ribbons, points, mine ? 0.16 : 0.12, FLOOR.path.y, color, alpha, old.d);
      if (robot.goal) {
        const [x, , z] = toWorld(layout, robot.goal[0] + 0.5, robot.goal[1] + 0.5);
        goals.square(x, FLOOR.goal.y, z, 0.96, color, alpha);
      }
    }
    ribbons.finish();
    goals.finish();
    hidden.visible = ribbons.mesh.visible;
  }, [snap, selected, tools.layers.paths, layout, ribbons, goals, hidden, driven]);

  useFrame(({ clock }) => {
    ribbons.mesh.material.map!.offset.x = snap.paused ? 0 : -(clock.elapsedTime * 0.9) % 1;
  });
  return <>{[ribbons.mesh, hidden, goals.mesh].map((m) => (
    <primitive key={m.uuid} object={m} dispose={null} />))}</>;
}

/** The same ribbons once more, faintly, only where racks hide them. */
function behind(mesh: Quads["mesh"]): Quads["mesh"] {
  const material = mesh.material.clone();
  material.depthFunc = GreaterDepth;
  material.polygonOffset = false;
  material.opacity = 0.3;
  const copy = new Mesh(mesh.geometry, material);
  copy.frustumCulled = false;
  copy.renderOrder = mesh.renderOrder;
  return copy;
}

function addRibbon(quads: Quads, points: [number, number, number][], half: number, y: number,
  color: string, alpha: number, start: number) {
  let total = 0;
  for (let i = 1; i < points.length; i++) total += gap(points[i - 1]!, points[i]!);
  let d = 0;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]!, b = points[i]!, length = gap(a, b);
    if (length < 1e-4) continue;
    const [ax, az] = side(points, i - 1, half), [bx, bz] = side(points, i, half);
    const u0 = (start + d) / TILE, u1 = (start + d + length) / TILE;
    // Fades out towards the end: the plan only covers the next seconds.
    const fade = (s: number) => alpha * Math.min(1, 0.12 + (total - s) / 3);
    quads.add([a[0] + ax, y, a[2] + az, b[0] + bx, y, b[2] + bz, b[0] - bx, y, b[2] - bz,
      a[0] - ax, y, a[2] - az], [u0, 1, u1, 1, u1, 0, u0, 0], color, fade(d), fade(d + length));
    d += length;
  }
}

type P3 = [number, number, number];
const gap = (a: P3, b: P3) => Math.hypot(b[0] - a[0], b[2] - a[2]);

/** Direction across the ribbon at a point, the mean of its two neighbouring stretches. */
function side(points: P3[], i: number, half: number): [number, number] {
  const a = points[Math.max(0, i - 1)]!, b = points[Math.min(points.length - 1, i + 1)]!;
  const length = gap(a, b) || 1;
  return [(half * (b[2] - a[2])) / length, (-half * (b[0] - a[0])) / length];
}
