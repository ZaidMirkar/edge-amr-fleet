import { Group, Mesh, MeshStandardMaterial, PlaneGeometry } from "three";
import type { Layout } from "../api";
import { toWorld } from "./frame";
import { BACKGROUND, useCutaway } from "./Lighting";
import { blocksOf } from "./Racks";
import { Atlas, Batch, Quads, canvas, clouds, seeded, texture, useBuilt, write } from "./textures";

/** Free strip between the map's edge and the wall. Station structures stand here. */
export const APRON = 1.3;
const WALL = 3;
const WHITE = "#c9d0d6", YELLOW = "#d09c25";

export default function Building({ layout }: { layout: Layout }) {
  return (
    <>
      <primitive object={useBuilt(buildFloor, layout)} />
      <Wall layout={layout} axis="z" side={-1} />
      <Wall layout={layout} axis="z" side={1} />
      <Wall layout={layout} axis="x" side={-1} />
      <Wall layout={layout} axis="x" side={1} />
    </>
  );
}

interface WallProps { layout: Layout; axis: "x" | "z"; side: number }

function Wall(props: WallProps) {
  const { layout, axis, side } = props;
  const at = (axis === "x" ? layout.width : layout.height) / 2 + APRON;
  const ref = useCutaway<Group>(axis, side, at);
  const turn = axis === "z" ? (side < 0 ? 0 : Math.PI) : side < 0 ? Math.PI / 2 : -Math.PI / 2;
  const length = (axis === "x" ? layout.height : layout.width) + 2 * APRON;
  // Dock doors stand in the north wall (local x = scene x); no column in front of them.
  const doors = axis === "z" && side < 0
    ? layout.stations.filter((s) => s.kind === "LOADING").map((s) => s.x + 0.5 - layout.width / 2)
    : [];
  const wall = useBuilt(() => buildWall(length, doors), layout);
  return (
    <group ref={ref} rotation-y={turn}
      position={axis === "z" ? [0, 0, side * at] : [side * at, 0, 0]}>
      <primitive object={wall} />
    </group>
  );
}

/** A wall along x, seen from +z. */
function buildWall(length: number, doors: number[]): Group {
  const group = new Group();
  const map = cladding();
  map.repeat.set(length / 2, 1);
  const face = new Mesh(new PlaneGeometry(length, WALL),
    new MeshStandardMaterial({ map, roughness: 0.6, metalness: 0.15 }));
  face.position.y = WALL / 2;
  face.receiveShadow = true;
  const steel = new Batch();
  steel.add([0, 0.14, 0.03], [length, 0.28, 0.06], "#3a444f");
  steel.add([0, WALL + 0.04, -0.05], [length + 0.2, 0.08, 0.22], "#46525f");
  const count = Math.round(length / 6);
  for (let i = 0; i <= count; i++) {
    const x = -length / 2 + 0.12 + ((length - 0.24) * i) / count;
    if (doors.some((d) => Math.abs(d - x) < 1.6)) continue;
    steel.add([x, WALL / 2, 0.07], [0.2, WALL, 0.14], "#5b6876");
  }
  const lamp = new Batch(); // light strip under the wall's cap
  lamp.add([0, WALL - 0.1, 0.05], [length - 0.6, 0.05, 0.05], "#ffffff");
  group.add(face, steel.build(new MeshStandardMaterial({ roughness: 0.5, metalness: 0.4 }),
    { cast: false }), lamp.build(new MeshStandardMaterial({
    color: "#000", emissive: "#dcebff", emissiveIntensity: 1.6 }), { cast: false }));
  return group;
}

function cladding() {
  return texture(canvas(256, 512, (ctx) => {
    const wall = ctx.createLinearGradient(0, 0, 0, 512);
    wall.addColorStop(0, "#c0ccd6"); // bright under the light strip
    wall.addColorStop(0.35, "#7f8d9a");
    wall.addColorStop(1, "#5c6975");
    ctx.fillStyle = wall;
    ctx.fillRect(0, 0, 256, 512);
    for (let x = 0; x < 256; x += 32) {
      ctx.fillStyle = "rgba(10,18,28,.28)"; ctx.fillRect(x, 0, 4, 512);
      ctx.fillStyle = "rgba(255,255,255,.12)"; ctx.fillRect(x + 4, 0, 3, 512);
    }
  }), true, true);
}

function buildFloor(layout: Layout): Group {
  const w = layout.width + 2 * APRON, h = layout.height + 2 * APRON;
  const group = new Group();
  const grain = polish();
  grain.repeat.set(w / 5, h / 5);
  const slab = new Mesh(new PlaneGeometry(w, h), new MeshStandardMaterial({
    map: concrete(layout, w, h), roughnessMap: grain, roughness: 0.6, metalness: 0,
    aoMap: grain, aoMapIntensity: 0.6, envMapIntensity: 1.7 }));
  slab.rotation.x = -Math.PI / 2;
  slab.receiveShadow = true;
  const edge = new Batch();
  edge.add([0, -0.17, 0], [w + 0.3, 0.3, h + 0.3], "#3b434c");
  const ground = new Mesh(new PlaneGeometry(400, 400),
    new MeshStandardMaterial({ color: BACKGROUND, roughness: 1, envMapIntensity: 0.3 }));
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.33;
  const rim = edge.build(new MeshStandardMaterial({ roughness: 0.9 }), { cast: false });
  group.add(ground, rim, slab, paint(layout), numbers(layout));
  return group;
}

/** The whole floor in one image: cloudy concrete, joints, tyre marks and soft contact shade. */
function concrete(layout: Layout, w: number, h: number) {
  const W = 2048, k = W / w, H = Math.round(h * k), random = seeded(4);
  return texture(canvas(W, H, (ctx) => {
    ctx.fillStyle = "#6a7178";
    ctx.fillRect(0, 0, W, H);
    clouds(ctx, W, H, 11, [9, 24, 70, 260, 1024], 0.1, 112, 80);
    ctx.save();
    ctx.translate(APRON * k, APRON * k);
    ctx.scale(k, k); // metres from here on, y downwards from the map's north edge
    ctx.lineWidth = 0.12;
    for (const z of layout.zones) { // rubber marks where the traffic is
      if (z.kind === "BAY") continue;
      for (const [x, y] of z.cells) {
        const cx = x + 0.5, cy = layout.height - y - 0.5, along = z.kind.endsWith("LANE")
          || z.kind === "AISLE";
        for (const side of [-0.22, 0.22]) {
          const o = side + (random() - 0.5) * 0.12, p = side + (random() - 0.5) * 0.12;
          ctx.strokeStyle = `rgba(30,34,40,${0.02 + random() * 0.045})`;
          ctx.beginPath();
          if (along) { ctx.moveTo(cx + o, cy - 0.6); ctx.lineTo(cx + p, cy + 0.6); }
          else { ctx.moveTo(cx - 0.6, cy + o); ctx.lineTo(cx + 0.6, cy + p); }
          ctx.stroke();
        }
      }
    }
    ctx.shadowColor = "rgba(8,12,18,.9)";
    ctx.shadowBlur = 0.32 * k; // shadows ignore the transform
    ctx.fillStyle = "rgba(38,44,52,.9)";
    for (const b of blocksOf(layout.racks)) {
      if (b.cells > 1) ctx.fillRect(b.x0 + 0.1, layout.height - b.y1 + 0.1, b.x1 - b.x0 - 0.2,
        b.y1 - b.y0 - 0.2);
    }
    ctx.restore();
    const joint = (x: number, y: number, a: number, b: number) => {
      ctx.fillStyle = "rgba(25,30,36,.38)"; ctx.fillRect(x, y, a, b);
      ctx.fillStyle = "rgba(255,255,255,.1)";
      ctx.fillRect(x + (a < b ? a : 0), y + (a < b ? 0 : b), a, b);
    };
    const nx = Math.round(w / 6), ny = Math.round(h / 6);
    for (let i = 1; i < nx; i++) joint(Math.round((W * i) / nx), 0, 2, H);
    for (let i = 1; i < ny; i++) joint(0, Math.round((H * i) / ny), W, 2);
  }));
}

/** Uneven gloss of a trowelled, sealed floor. Also gives close-ups a fine grain. */
function polish() {
  return texture(canvas(512, 512, (ctx) => {
    ctx.fillStyle = "#c8c8c8";
    ctx.fillRect(0, 0, 512, 512);
    clouds(ctx, 512, 512, 21, [90, 256, 512], 0.28, 185, 70);
  }), false, true);
}

/** Lines and arrows. All derived from the traffic zones of the map. */
function paint(layout: Layout) {
  const lines = new Quads();
  const line = (x: number, y: number, w: number, h: number, color: string) => {
    const [wx, , wz] = toWorld(layout, x, y);
    lines.floor(wx, wz, w, h, color);
  };
  for (const b of blocksOf(layout.racks)) {
    if (b.cells < 2) continue; // yellow frame around every rack block
    const cx = (b.x0 + b.x1) / 2, cy = (b.y0 + b.y1) / 2, w = b.x1 - b.x0, h = b.y1 - b.y0;
    for (const y of [b.y0 - 0.035, b.y1 + 0.035]) line(cx, y, w + 0.14, 0.07, YELLOW);
    for (const x of [b.x0 - 0.035, b.x1 + 0.035]) line(x, cy, 0.07, h, YELLOW);
  }
  for (const z of layout.zones) {
    const xs = z.cells.map((c) => c[0]), ys = z.cells.map((c) => c[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs) + 1, y0 = Math.min(...ys);
    const y1 = Math.max(...ys) + 1, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    if (z.kind === "CROSS_AISLE" && y1 - y0 === 2) {
      for (let x = x0 + 0.5; x < x1; x++) line(x, cy, 0.5, 0.07, WHITE);
      arrow(lines, layout, cx, y0 + 0.5, 0);
      arrow(lines, layout, cx, y1 - 0.5, Math.PI);
    } else if (z.kind === "SIDE_LANE" && x1 - x0 === 2) {
      for (let y = y0 + 0.5; y < y1; y++) line(cx, y, 0.07, 0.5, WHITE);
      for (const y of [y0 + 1.5, y1 - 1.5]) {
        arrow(lines, layout, x0 + 0.5, y, -Math.PI / 2);
        arrow(lines, layout, x1 - 0.5, y, Math.PI / 2);
      }
    } else if (z.kind === "AISLE") {
      for (const y of [y0 - 0.06, y1 + 0.06]) { // give-way line at both mouths
        for (const x of [-0.3, 0, 0.3]) line(cx + x, y, 0.18, 0.1, WHITE);
      }
    }
  }
  return lines.build(new MeshStandardMaterial({
    vertexColors: true, roughness: 0.55, transparent: true, opacity: 0.72, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
}

/** Traffic keeps right. ``angle`` 0 points east. Head and shaft are narrow rectangles. */
function arrow(lines: Quads, layout: Layout, x: number, y: number, angle: number) {
  const [wx, , wz] = toWorld(layout, x, y);
  const part = (ahead: number, left: number, w: number, h: number, turn: number) => {
    const c = Math.cos(angle), s = Math.sin(angle);
    lines.floor(wx + ahead * c - left * s, wz - ahead * s - left * c, w, h, WHITE, undefined,
      angle + turn);
  };
  part(-0.05, 0, 0.5, 0.06, 0);
  part(0.17, 0.075, 0.26, 0.06, -Math.PI / 4);
  part(0.17, -0.075, 0.26, 0.06, Math.PI / 4);
}

/** Aisle names of the map (A1, B1, ...): on the floor and on plates at the rack ends. */
function numbers(layout: Layout) {
  const aisles = layout.zones.filter((z) => z.kind === "AISLE");
  const atlas = new Atlas(aisles.flatMap(({ id }) => [
    [id, (ctx, w, h) => write(ctx, id, w / 2, h / 2 + 6, 118, "#fff")],
    [`${id}*`, (ctx, w, h) => {
      ctx.fillStyle = "#17437f"; ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 5; ctx.strokeRect(9, 9, w - 18, h - 18);
      write(ctx, id, w / 2, h / 2 + 5, 88, "#fff");
    }],
  ]));
  const quads = new Quads();
  for (const z of aisles) {
    const ys = z.cells.map((c) => c[1]), y0 = Math.min(...ys), y1 = Math.max(...ys) + 1;
    const x = z.cells[0]![0] + 0.5;
    for (const y of [y0 + 0.45, y1 - 0.45]) {
      const [wx, , wz] = toWorld(layout, x, y);
      quads.floor(wx, wz, 0.92, 0.46, "#e8edf1", atlas.rect(z.id), 0, 0.009);
    }
    const plate = atlas.rect(`${z.id}*`); // on the end frame right of the aisle
    const [px, , pz] = toWorld(layout, x + 1, y0), [, , nz] = toWorld(layout, x, y1);
    quads.add([px, 2.0, pz + 0.01], [1, 0, 0], [0, 1, 0], 0.62, 0.31, "#fff", plate);
    quads.add([px, 2.0, nz - 0.01], [-1, 0, 0], [0, 1, 0], 0.62, 0.31, "#fff", plate);
  }
  return quads.build(new MeshStandardMaterial({
    map: atlas.map, vertexColors: true, roughness: 0.55, transparent: true, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }));
}
