import { CylinderGeometry, Group, MeshStandardMaterial } from "three";
import type { Layout } from "../api";
import { toWorld } from "./frame";
import { APRON } from "./Building";
import { useCutaway } from "./Lighting";
import { blocksOf } from "./Racks";
import { Atlas, Batch, Quads, useBuilt, write } from "./textures";

type Station = Layout["stations"][number];
type Kind = Station["kind"];

const TINT: Record<Kind, string> = {
  PARKING: "#8b98a8", CHARGER: "#12d6b0", DROP: "#ff7a33", LOADING: "#3b9dff",
};
const DARK = "#2b323a", YELLOW = "#e9b421";

export default function Stations({ layout }: { layout: Layout }) {
  const doors = useCutaway<Group>("z", -1, layout.height / 2 + APRON);
  return (
    <>
      <primitive object={useBuilt(buildStations, layout)} />
      <group ref={doors}><primitive object={useBuilt(buildDoors, layout)} /></group>
    </>
  );
}

/** Places parts relative to a bay: ``x`` to the side, ``out`` metres outwards from the map's edge
 * (negative is inside the cell). Structures keep to positive ``out``: robots drive
 * into the cell. */
function placer(layout: Layout, cellX: number, cellY: number) {
  const south = cellY < layout.height / 2;
  const [cx, , edge] = toWorld(layout, cellX + 0.5, south ? 0 : layout.height);
  const s = south ? 1 : -1;
  return (x: number, y: number, out: number): [number, number, number] =>
    [cx + x, y, edge + s * out];
}
type Place = ReturnType<typeof placer>;

function buildStations(layout: Layout): Group {
  const steel = new Batch(), rollers = new Batch(), glow = new Batch();
  const lines = new Quads(), signs = new Quads(), names = new Quads();
  const atlas = labels(layout.stations, ["PARKING", "LOADING"]);
  for (const s of layout.stations) {
    const at = placer(layout, s.x, s.y), south = s.y < layout.height / 2;
    bay(lines, at, s.kind);
    if (s.kind === "CHARGER") charger(steel, glow, at);
    if (s.kind === "DROP") conveyor(steel, rollers, at);
    if (s.kind === "LOADING") dock(steel, lines, at);
    if (s.kind === "PARKING") steel.add(at(0, 0.06, 0.1), [0.7, 0.12, 0.12], YELLOW); // wheel stop
    if (s.kind === "PARKING" || s.kind === "LOADING") {
      const [x, , z] = at(0, 0, 0.62);
      names.floor(x, z, 0.96, 0.48, "#dfe5ea", atlas.rect(s.id), 0, 0.03);
    } else sign(steel, signs, at, atlas, s.id, south);
  }
  for (const b of blocksOf(layout.racks)) {
    if (b.cells === 1) divider(steel, rollers, placer(layout, b.x0, b.y0));
  }
  const flat = { vertexColors: true, depthWrite: false, polygonOffset: true, transparent: true };
  const group = new Group();
  group.add(
    steel.build(new MeshStandardMaterial({ roughness: 0.45, metalness: 0.3 })),
    rollers.build(new MeshStandardMaterial({ roughness: 0.3, metalness: 0.55 }),
      { geometry: new CylinderGeometry(0.5, 0.5, 1, 14) }),
    glow.build(new MeshStandardMaterial({
      color: "#063", emissive: TINT.CHARGER, emissiveIntensity: 1.3 }), { cast: false }),
    lines.build(new MeshStandardMaterial({ ...flat, roughness: 0.55, opacity: 0.8,
      polygonOffsetFactor: -2, polygonOffsetUnits: -2 })),
    names.build(new MeshStandardMaterial({ ...flat, map: atlas.map, roughness: 0.55,
      polygonOffsetFactor: -3, polygonOffsetUnits: -3 })),
    signs.build(new MeshStandardMaterial({ map: atlas.map, emissiveMap: atlas.map,
      emissive: "#fff", emissiveIntensity: 0.4, roughness: 0.5 })),
  );
  return group;
}

/** Painted outline of the cell, in the colour of its purpose, open towards the lane. */
function bay(lines: Quads, at: Place, kind: Kind) {
  const color = kind === "PARKING" ? "#dfe5ea" : TINT[kind];
  const strip = (x: number, out: number, w: number, d: number) => {
    const [wx, , wz] = at(x, 0, out);
    lines.floor(wx, wz, w, d, color);
  };
  for (const x of [-0.455, 0.455]) strip(x, -0.5, 0.07, 0.98);
  strip(0, -0.045, 0.84, 0.07);
  for (const x of [-0.33, 0.33]) strip(x, -0.955, 0.18, 0.07);
}

function charger(steel: Batch, glow: Batch, at: Place) {
  steel.add(at(0, 0.008, -0.2), [0.34, 0.016, 0.3], "#b9a06a"); // contact plate, flat in the floor
  steel.add(at(0, 0.13, 0.14), [0.5, 0.26, 0.2], DARK);
  for (const y of [0.11, 0.18]) steel.add(at(0, y, 0.03), [0.34, 0.025, 0.05], "#d9b25f");
  steel.add(at(0, 0.03, 0.45), [0.2, 0.05, 0.5], DARK); // cable duct
  steel.add(at(0, 0.42, 0.86), [0.62, 0.84, 0.34], "#d4dae0");
  steel.add(at(0, 0.04, 0.86), [0.68, 0.08, 0.4], DARK);
  for (const x of [-0.27, 0.27]) glow.add(at(x, 0.42, 0.685), [0.03, 0.66, 0.02]);
  glow.add(at(0, 0.265, 0.14), [0.46, 0.012, 0.03]);
}

/** Hand-over table: a short roller conveyor that leads out of the hall. */
function conveyor(steel: Batch, rollers: Batch, at: Place) {
  for (const x of [-0.42, 0.42]) {
    steel.add(at(x, 0.46, 0.64), [0.06, 0.14, 1.2], TINT.DROP);
    for (const out of [0.12, 1.12]) steel.add(at(x, 0.2, out), [0.06, 0.4, 0.06], DARK);
  }
  steel.add(at(0, 0.36, 0.64), [0.78, 0.03, 1.16], DARK);
  for (let i = 0; i < 9; i++) {
    rollers.add(at(0, 0.48, 0.1 + i * 0.135), [0.085, 0.78, 0.085], "#c3ccd4", [0, 0, Math.PI / 2]);
  }
}

/** Dock leveller with hazard edge and rubber bumpers. The door itself is in ``buildDoors``. */
function dock(steel: Batch, lines: Quads, at: Place) {
  steel.add(at(0, 0.012, 0.66), [1.5, 0.024, 1.2], "#69747f");
  for (let i = 0; i < 12; i++) {
    const [x, , z] = at(-0.69 + i * 0.125, 0, 0.12);
    lines.floor(x, z, 0.125, 0.12, i % 2 ? "#1c2025" : YELLOW, undefined, 0, 0.028);
  }
  for (const x of [-0.86, 0.86]) {
    steel.add(at(x, 0.4, 1.0), [0.14, 0.8, 0.14], YELLOW);
    steel.add(at(x, 0.5, 1.0), [0.145, 0.14, 0.145], "#22262b");
  }
}

/** Tilted plates, readable from the overview camera, from above and from inside the hall. */
function sign(steel: Batch, signs: Quads, at: Place, atlas: Atlas, id: string, south: boolean) {
  const rect = atlas.rect(id), k = Math.SQRT1_2;
  // In the south the plate must stay low, or it would hide the bay from the overview camera.
  const [x, y, z] = south ? at(0, 0.98, 1.0) : at(0, 1.35, 1.12);
  signs.add([x, y, z], [1, 0, 0], [0, k, -k], 0.96, 0.48, "#fff", rect);
  steel.add([x, y - 0.02, z - 0.02], [1.0, 0.52, 0.025], DARK, [-Math.PI / 4, 0, 0]);
  if (!south) {
    for (const side of [-0.4, 0.4]) steel.add([x + side, y / 2, z - 0.06], [0.05, y, 0.05], DARK);
    return;
  }
  steel.add([x, y - 0.12, z - 0.02], [0.06, 0.24, 0.06], DARK);
  signs.add([x, y - 0.1, z - 0.21], [-1, 0, 0], [0, 1, 0], 0.72, 0.36, "#fff", rect);
}

/** Between two bays: a low kerb with a rail and two bollards. */
function divider(steel: Batch, rollers: Batch, at: Place) {
  steel.add(at(0, 0.05, -0.48), [0.5, 0.1, 0.9], "#5d6771");
  steel.add(at(0, 0.5, -0.48), [0.05, 0.1, 0.72], YELLOW);
  steel.add(at(0, 0.28, -0.48), [0.05, 0.06, 0.72], YELLOW);
  for (const out of [-0.14, -0.82]) {
    rollers.add(at(0, 0.38, out), [0.13, 0.7, 0.13], YELLOW);
    rollers.add(at(0, 0.6, out), [0.134, 0.09, 0.134], "#22262b");
  }
}

/** Roller doors in the north wall, one behind every loading station. */
function buildDoors(layout: Layout): Group {
  const parts = new Batch(), signs = new Quads();
  const docks = layout.stations.filter((s) => s.kind === "LOADING");
  const atlas = labels(docks, []);
  for (const s of docks) {
    const at = placer(layout, s.x, s.y), south = s.y < layout.height / 2;
    if (south) continue; // doors belong to the north wall's cutaway
    const w = 2.1, h = 2.15, out = APRON - 0.06;
    for (let i = 0; i < 12; i++) {
      parts.add(at(0, (h * (i + 0.5)) / 12, out), [w, h / 12 - 0.02, 0.06],
        i % 2 ? "#b9c4ce" : "#c6d0d9");
    }
    for (const x of [-1, 1]) {
      parts.add(at(x * (w / 2 + 0.09), h / 2, out - 0.05), [0.18, h, 0.2], "#2b323a");
    }
    parts.add(at(0, h + 0.12, out - 0.05), [w + 0.36, 0.24, 0.22], "#1f5fae");
    signs.add(at(0, h + 0.5, out - 0.08), [1, 0, 0], [0, 1, 0], 0.96, 0.48, "#fff",
      atlas.rect(s.id));
  }
  const group = new Group();
  group.add(parts.build(new MeshStandardMaterial({ roughness: 0.45, metalness: 0.3 }),
    { cast: false }), signs.build(new MeshStandardMaterial({ map: atlas.map, roughness: 0.5,
    emissiveMap: atlas.map, emissive: "#fff", emissiveIntensity: 0.4 })));
  return group;
}

/** ``painted`` kinds: white letters for the floor. Others: a plate with a symbol and the id. */
function labels(stations: Station[], painted: Kind[]): Atlas {
  return new Atlas(stations.map((s) => [s.id, (ctx, w, h) => {
    if (painted.includes(s.kind)) return write(ctx, s.id, w / 2, h / 2 + 5, 92, "#fff");
    ctx.fillStyle = "#131a22";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = TINT[s.kind];
    ctx.fillRect(0, 0, 92, h);
    symbol(ctx, s.kind);
    write(ctx, s.id, 172, h / 2 + 4, 66, "#fff");
  }]));
}

function symbol(ctx: CanvasRenderingContext2D, kind: Kind) {
  const shape = (points: [number, number][]) => {
    ctx.beginPath();
    points.forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.closePath();
    ctx.fill();
  };
  ctx.fillStyle = "#0d1319";
  if (kind === "CHARGER") {
    shape([[54, 16], [22, 70], [43, 70], [36, 112], [70, 54], [49, 54]]);
  } else if (kind === "DROP") { // arrow down onto a table
    shape([[36, 18], [56, 18], [56, 52], [72, 52], [46, 82], [20, 52], [36, 52]]);
    ctx.fillRect(16, 94, 60, 12);
  } else { // dock door with an arrow into the hall
    ctx.fillRect(14, 18, 64, 10);
    ctx.fillRect(14, 18, 9, 92);
    ctx.fillRect(69, 18, 9, 92);
    shape([[39, 38], [53, 38], [53, 72], [66, 72], [46, 100], [26, 72], [39, 72]]);
  }
}
