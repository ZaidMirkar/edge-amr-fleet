import { BoxGeometry, Color, Group, MeshStandardMaterial } from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Layout, XY } from "../api";
import { toWorld } from "./frame";
import { TOP_SHELF, isJobShelf } from "./shelf";
import { Batch, canvas, clouds, seeded, texture, useBuilt } from "./textures";

// Height of the pallets' underside. Kept low, so that the overview still sees into the aisles.
const LEVELS = [0, 0.8, TOP_SHELF];
const TOP = 2.2;
const BLUE = "#3d6194", ORANGE = "#e87a3a", YELLOW = "#e9b421";

export interface Block { x0: number; y0: number; x1: number; y1: number; cells: number }

/** Connected rack cells. A block of one cell is a divider between two station bays. */
export function blocksOf(racks: XY[]): Block[] {
  const open = new Set(racks.map(([x, y]) => `${x},${y}`));
  const blocks: Block[] = [];
  for (const [x, y] of racks) {
    if (!open.delete(`${x},${y}`)) continue;
    const b = { x0: x, y0: y, x1: x + 1, y1: y + 1, cells: 0 };
    const queue: XY[] = [[x, y]];
    for (let c = queue.pop(); c; c = queue.pop()) {
      const [cx, cy] = c;
      b.cells++;
      b.x0 = Math.min(b.x0, cx); b.x1 = Math.max(b.x1, cx + 1);
      b.y0 = Math.min(b.y0, cy); b.y1 = Math.max(b.y1, cy + 1);
      for (const n of [[cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]] as XY[]) {
        if (open.delete(`${n[0]},${n[1]}`)) queue.push(n);
      }
    }
    blocks.push(b);
  }
  return blocks;
}

export default function Racks({ layout }: { layout: Layout }) {
  return <primitive object={useBuilt(buildRacks, layout)} />;
}

type Parts = Record<"steel" | "decks" | "pallets" | "cartons" | "wraps" | "totes", Batch>;

function buildRacks(layout: Layout): Group {
  const parts: Parts = {
    steel: new Batch(), decks: new Batch(), pallets: new Batch(), cartons: new Batch(),
    wraps: new Batch(), totes: new Batch(),
  };
  const random = seeded(20260);
  for (const b of blocksOf(layout.racks)) {
    if (b.cells < 2) continue;
    for (let x = b.x0; x < b.x1; x++) row(layout, parts, b, x, random);
  }
  const group = new Group();
  group.add(
    parts.steel.build(new MeshStandardMaterial({ roughness: 0.42, metalness: 0.25 })),
    parts.decks.build(new MeshStandardMaterial({
      map: wire(), roughness: 0.5, metalness: 0.5 }), { cast: false }),
    parts.pallets.build(new MeshStandardMaterial({ roughness: 0.9 }),
      { geometry: palletShape(), cast: false }),
    parts.cartons.build(new MeshStandardMaterial({ map: cardboard(), roughness: 0.82 }),
      { geometry: atlasBox() }),
    parts.wraps.build(new MeshStandardMaterial({ map: film(), roughness: 0.24, metalness: 0 })),
    parts.totes.build(new MeshStandardMaterial({ map: toteSide(), roughness: 0.5 })),
  );
  return group;
}

/** One rack, a cell deep, along the map's y axis: frames, beams, decks and goods. */
function row(layout: Layout, parts: Parts, b: Block, x: number, random: () => number) {
  const [cx, , south] = toWorld(layout, x + 0.5, b.y0);
  const length = b.y1 - b.y0, north = south - length;
  const { steel, decks } = parts;
  const posts: number[] = [];
  for (let i = 0; i < length; i += 2) posts.push(i);
  posts.push(length);
  const at = posts.map((p) => south - Math.min(length - 0.12, Math.max(0.12, p)));
  for (const z of at) frame(steel, cx, z);
  for (let i = 1; i < at.length; i++) {
    const z = (at[i - 1]! + at[i]!) / 2, span = at[i - 1]! - at[i]!;
    for (const y of LEVELS.slice(1)) {
      for (const side of [-0.42, 0.42]) {
        steel.add([cx + side, y - 0.075, z], [0.05, 0.11, span - 0.07], ORANGE);
      }
      decks.add([cx, y - 0.015, z], [0.8, 0.02, span - 0.08], "#aab4bf");
    }
  }
  for (const z of [south - 0.045, north + 0.045]) { // impact guards at both ends
    steel.add([cx, 0.2, z], [0.96, 0.16, 0.06], YELLOW);
    steel.add([cx - 0.4, 0.15, z], [0.1, 0.3, 0.075], "#22262b");
    steel.add([cx + 0.4, 0.15, z], [0.1, 0.3, 0.075], "#22262b");
  }
  for (let i = 0; i < length; i++) {
    const inward = i === 0 ? -0.07 : i === length - 1 ? 0.07 : 0;
    LEVELS.forEach((y, level) => {
      if (level === 2 && isJobShelf(layout, x, b.y0 + i)) return; // kept for the loads of jobs
      pallet(parts, cx, y, south - i - 0.5 + inward, level, random);
    });
  }
}

function frame(steel: Batch, x: number, z: number) {
  for (const side of [-0.42, 0.42]) {
    steel.add([x + side, TOP / 2, z], [0.07, TOP, 0.065], BLUE);
    steel.add([x + side, 0.01, z], [0.13, 0.02, 0.12], "#59636e");
  }
  const step = 0.52, tilt = Math.atan2(step, 0.78);
  for (let i = 0; i < 4; i++) {
    steel.add([x, 0.1 + step * (i + 0.5), z], [0.98, 0.03, 0.03], BLUE,
      [0, 0, i % 2 ? tilt : -tilt]);
  }
}

const KRAFT = ["#b98a58", "#aa7a49", "#c29767", "#9d6f43", "#b48d62"];
const FILM = ["#a9b3bb", "#b59d7c", "#93a3b3", "#b8ab96"];
const TOTE = ["#33587e", "#4d5964", "#33587e", "#727d88"];
const pick = <T,>(list: T[], random: () => number): T => list[Math.floor(random() * list.length)]!;

/** Goods on the lower levels get less light. Cheaper than real ambient occlusion. */
const shade = (color: string, level: number) =>
  new Color(color).multiplyScalar([0.72, 0.86, 1][level] ?? 1);

function pallet(parts: Parts, x: number, y: number, z: number, level: number,
  random: () => number) {
  const kind = random();
  if (kind < 0.1) return; // empty place
  const wood = new Color("#a8845a").offsetHSL(0, 0, (random() - 0.5) * 0.1);
  parts.pallets.add([x, y, z], [1, 1, 1], wood.multiplyScalar(level ? 0.95 : 0.8));
  if (kind < 0.14) return; // empty pallet
  const base = y + 0.125, turn = (random() - 0.5) * 0.05;
  if (kind < 0.34) {
    const h = 0.36 + random() * (level === 2 ? 0.1 : 0.2);
    parts.wraps.add([x, base + h / 2, z], [0.82, h, 0.74], shade(pick(FILM, random), level),
      [0, turn, 0]);
    return;
  }
  const isTote = kind < 0.44;
  const [nx, nz] = pick<[number, number]>(
    isTote ? [[2, 1]] : [[2, 2], [2, 1], [2, 2], [1, 2], [3, 2]], random);
  const h = isTote ? 0.21 : pick([0.2, 0.28, 0.34], random);
  const layers = Math.max(1, Math.floor(((level === 2 ? 0.4 : 0.46) + random() * 0.13) / h));
  const color = isTote ? pick(TOTE, random) : random() < 0.08 ? "#b9bfc4" : pick(KRAFT, random);
  const w = 0.84 / nx, d = 0.76 / nz;
  for (let l = 0; l < layers; l++) {
    for (let i = 0; i < nx * nz; i++) {
      if (l === layers - 1 && l > 0 && random() < 0.28) continue; // partly picked top layer
      const shape: [number, number, number] = [w - 0.016, h - 0.006, d - 0.016];
      const tint = shade(color, level).offsetHSL(0, 0, (random() - 0.5) * 0.06);
      (isTote ? parts.totes : parts.cartons).add([
        x - 0.42 + w * ((i % nx) + 0.5) + (random() - 0.5) * 0.012, base + h * (l + 0.5),
        z - 0.38 + d * (Math.floor(i / nx) + 0.5) + (random() - 0.5) * 0.012,
      ], shape, tint, [0, (random() - 0.5) * 0.06 + (random() < 0.5 ? Math.PI : 0), 0]);
    }
  }
}

/** Origin at the middle of the underside. */
function palletShape() {
  const bar = (w: number, h: number, d: number, x: number, y: number, z: number) =>
    new BoxGeometry(w, h, d).translate(x, y, z);
  const pieces = [-0.38, 0, 0.38].map((x) => bar(0.09, 0.09, 0.78, x, 0.05, 0));
  for (const z of [-0.34, -0.17, 0, 0.17, 0.34]) pieces.push(bar(0.86, 0.025, 0.11, 0, 0.108, z));
  const merged = mergeGeometries(pieces);
  pieces.forEach((p) => p.dispose());
  return merged;
}

/** A box whose sides use different thirds of the texture: labelled side, plain side, top. */
function atlasBox() {
  const g = new BoxGeometry(1, 1, 1);
  const third = [0, 1, 2, 2, 1, 0], uv = g.getAttribute("uv");
  for (let i = 0; i < uv.count; i++) {
    uv.setX(i, (third[Math.floor(i / 4)]! + 0.004 + 0.992 * uv.getX(i)) / 3);
  }
  return g;
}

function cardboard() {
  return texture(canvas(768, 256, (ctx) => {
    ctx.fillStyle = "#f4f0ea";
    ctx.fillRect(0, 0, 768, 256);
    clouds(ctx, 768, 256, 5, [12, 96, 384], 0.1, 190, 60);
    for (let i = 0; i < 3; i++) {
      const x = i * 256;
      ctx.fillStyle = "rgba(255,240,205,.55)"; // tape
      if (i === 2) ctx.fillRect(x, 112, 256, 32);
      else ctx.fillRect(x + 112, 0, 32, 70);
      ctx.strokeStyle = "rgba(60,35,10,.5)"; // darker edges read as folds and gaps
      ctx.lineWidth = 7;
      ctx.strokeRect(x, 0, 256, 256);
    }
    ctx.fillStyle = "#fff"; // shipping label
    ctx.fillRect(150, 110, 84, 100);
    ctx.fillStyle = "#30343a";
    for (let k = 0; k < 22; k++) ctx.fillRect(158 + k * 3.1, 168, k % 3 ? 1.2 : 2.2, 32);
    for (const [y, w] of [[120, 60], [132, 44], [144, 52]] as const) ctx.fillRect(158, y, w, 4);
    ctx.strokeStyle = "rgba(50,35,20,.6)"; // "this side up"
    ctx.lineWidth = 6;
    for (const x of [290, 322]) {
      ctx.beginPath();
      ctx.moveTo(x, 225); ctx.lineTo(x, 180); ctx.moveTo(x - 10, 193); ctx.lineTo(x, 180);
      ctx.lineTo(x + 10, 193);
      ctx.stroke();
    }
  }));
}

/** Stretch film over stacked cartons. */
function film() {
  const random = seeded(77);
  return texture(canvas(256, 256, (ctx) => {
    ctx.fillStyle = "#d9d6d0";
    ctx.fillRect(0, 0, 256, 256);
    ctx.strokeStyle = "rgba(70,60,50,.35)";
    ctx.lineWidth = 4;
    for (const v of [85, 171]) {
      ctx.strokeRect(-5, v, 266, 0.1);
      ctx.strokeRect(v, -5, 0.1, 266);
    }
    for (let i = 0; i < 70; i++) {
      const y = random() * 300 - 20;
      ctx.strokeStyle = `rgba(255,255,255,${0.08 + random() * 0.3})`;
      ctx.lineWidth = 1 + random() * 7;
      ctx.beginPath();
      ctx.moveTo(0, y); ctx.lineTo(256, y - 14 - random() * 26);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(40,45,55,.4)";
    ctx.lineWidth = 6;
    ctx.strokeRect(0, 0, 256, 256);
  }));
}

function toteSide() {
  return texture(canvas(128, 128, (ctx) => {
    ctx.fillStyle = "#e4e6e8";
    ctx.fillRect(0, 0, 128, 128);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, 128, 18);
    ctx.fillStyle = "rgba(0,0,0,.28)";
    ctx.fillRect(0, 18, 128, 5);
    for (const x of [6, 36, 88, 118]) ctx.fillRect(x, 22, 4, 106);
    ctx.fillRect(46, 34, 36, 14);
  }));
}

function wire() {
  const t = texture(canvas(128, 128, (ctx) => {
    ctx.fillStyle = "#1c2126";
    ctx.fillRect(0, 0, 128, 128);
    ctx.fillStyle = "#d5dbe0";
    for (let i = 0; i < 4; i++) {
      ctx.fillRect(i * 32, 0, 6, 128);
      ctx.fillRect(0, i * 32, 128, 4);
    }
  }), true, true);
  t.repeat.set(4, 8);
  return t;
}
