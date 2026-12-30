import {
  BoxGeometry, BufferAttribute, Color, CylinderGeometry, DynamicDrawUsage,
  ExtrudeGeometry, Group, InstancedMesh, Matrix4, MeshBasicMaterial, MeshStandardMaterial,
  PlaneGeometry, Quaternion, Shape, Sphere, Vector3,
} from "three";
import type { BufferGeometry, Material } from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { canvasTexture } from "./labels";

/** Geometry of robots and loads. Every part exists once and is drawn as instances, so that twenty
 * robots cost as many draw calls as one. Lengths in metres, the front points along +x. */

// -- small modelling helpers ---------------------------------------------------------------------

/** Gives all vertices one colour, so that differently coloured parts can share a mesh. */
export function paint(geometry: BufferGeometry, color: string): BufferGeometry {
  const plain = geometry.index ? geometry.toNonIndexed() : geometry;
  if (plain !== geometry) geometry.dispose();
  plain.deleteAttribute("uv");
  const count = plain.getAttribute("position").count;
  const { r, g, b } = new Color(color);
  const colors = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) colors.set([r, g, b], i * 3);
  plain.setAttribute("color", new BufferAttribute(colors, 3));
  return plain;
}

export function join(parts: BufferGeometry[]): BufferGeometry {
  const whole = mergeGeometries(parts)!;
  for (const part of parts) part.dispose();
  return whole;
}

export function block(l: number, h: number, w: number, x: number, y: number, z: number) {
  return new BoxGeometry(l, h, w).translate(x, y, z);
}

/** Lying cylinder with its axis across the robot. */
function disc(radius: number, width: number, x: number, y: number, z: number, sides = 24) {
  return new CylinderGeometry(radius, radius, width, sides).rotateX(Math.PI / 2).translate(x, y, z);
}

/** Plate with rounded corners and softened edges between the heights y0 and y1. */
export function slab(l: number, w: number, radius: number, y0: number, y1: number, soft = 0.006,
  x = 0): BufferGeometry {
  const a = l / 2 - soft, b = w / 2 - soft, r = Math.max(0.001, radius - soft);
  const shape = new Shape();
  shape.moveTo(-a + r, -b);
  shape.lineTo(a - r, -b); shape.absarc(a - r, -b + r, r, -Math.PI / 2, 0, false);
  shape.lineTo(a, b - r); shape.absarc(a - r, b - r, r, 0, Math.PI / 2, false);
  shape.lineTo(-a + r, b); shape.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI, false);
  shape.lineTo(-a, -b + r); shape.absarc(-a + r, -b + r, r, Math.PI, 1.5 * Math.PI, false);
  return new ExtrudeGeometry(shape, {
    depth: Math.max(0.0005, y1 - y0 - 2 * soft), curveSegments: 6, bevelEnabled: soft > 0,
    bevelThickness: soft, bevelSize: soft, bevelSegments: soft > 0.008 ? 2 : 1,
  }).rotateX(-Math.PI / 2).translate(x, y0 + soft, 0);
}

// -- robot ---------------------------------------------------------------------------------------

const LENGTH = 0.62, WIDTH = 0.46, CORNER = 0.12; // stays inside a circle of 0.35 m
export const WHEEL_RADIUS = 0.075;
export const TRACK = 0.226;          // drive wheels, left and right of the middle
export const DECK_LOW = 0.288;       // top of the lifting plate
export const DECK_HIGH = 0.378;
const STAND_HEIGHT = 0.362;          // loads outside the bays wait at this height

const GRAPHITE = "#2a2f37", SHELL = "#9ea8b4", RUBBER = "#0e1013", STEEL = "#6f7883";

function bodyGeometry() {
  const parts = [
    paint(slab(0.56, 0.38, 0.1, 0.04, 0.08), RUBBER),
    paint(slab(LENGTH, WIDTH, CORNER, 0.066, 0.216, 0.01), GRAPHITE),
    paint(slab(LENGTH - 0.01, WIDTH - 0.01, CORNER, 0.218, 0.256, 0.01), SHELL),
    // Dark inset around the lifting plate, so that the top does not look like one lump.
    paint(slab(0.45, 0.36, 0.05, 0.25, 0.2575, 0.001, -0.05), "#1a1e24"),
    paint(slab(0.24, WIDTH + 0.01, CORNER, 0.07, 0.096, 0.006, LENGTH / 2 + 0.005 - 0.12), RUBBER),
    paint(slab(0.24, WIDTH + 0.01, CORNER, 0.07, 0.096, 0.006, -LENGTH / 2 - 0.005 + 0.12), RUBBER),
    // Socket of the lidar puck.
    paint(new CylinderGeometry(0.043, 0.047, 0.008, 24).translate(0.232, 0.259, 0), "#1a1e24"),
  ];
  for (const side of [1, -1]) {
    parts.push(
      // Wheel arch, service hatch and its seam, emergency stop button.
      paint(disc(0.09, 0.006, 0, 0.082, side * (WIDTH / 2 - 0.001), 28), "#111418"),
      paint(block(0.1, 0.034, 0.003, -0.19 + 0.02, 0.187 + 0.004, side * WIDTH / 2), "#39404a"),
      paint(new CylinderGeometry(0.02, 0.022, 0.006, 20).translate(-0.262, 0.258, side * 0.12),
        "#d9b021"),
      paint(new CylinderGeometry(0.013, 0.013, 0.014, 20).translate(-0.262, 0.265, side * 0.12),
        "#c3202c"),
      paint(disc(0.03, 0.02, 0.2, 0.031, side * 0.11, 16), "#24282d"),
      paint(disc(0.03, 0.02, -0.2, 0.031, side * 0.11, 16), "#24282d"),
    );
    for (let i = 0; i < 4; i++) {
      const slit = block(0.004, 0.026, 0.003, 0.14 + i * 0.014, 0.19, side * WIDTH / 2);
      parts.push(paint(slit, RUBBER));
    }
  }
  return join(parts);
}

const glassGeometry = () => join([
  // Front laser scanner window that wraps around the corners, and the rear one.
  paint(slab(0.25, WIDTH + 0.004, CORNER, 0.106, 0.142, 0.002, LENGTH / 2 + 0.002 - 0.125),
    "#07090d"),
  paint(slab(0.25, WIDTH + 0.004, CORNER, 0.106, 0.142, 0.002, -LENGTH / 2 - 0.002 + 0.125),
    "#07090d"),
  paint(block(0.004, 0.026, 0.11, LENGTH / 2, 0.193, 0), "#07090d"), // camera
]);

const ringGeometry = () => slab(LENGTH + 0.005, WIDTH + 0.005, CORNER, 0.153, 0.168, 0.0015);

function lampGeometry() {
  const lamps = [0.135, -0.135].flatMap((z) => [
    paint(block(0.008, 0.018, 0.06, LENGTH / 2 - 0.002, 0.193, z), "#eef5ff"),
    paint(block(0.008, 0.012, 0.05, -LENGTH / 2 + 0.002, 0.193, z), "#e0162b"),
  ]);
  return join(lamps);
}

function wheelGeometry() {
  const parts = [paint(disc(WHEEL_RADIUS, 0.034, 0, 0, 0, 28), RUBBER)];
  for (const side of [1, -1]) {
    parts.push(paint(disc(0.05, 0.002, 0, 0, side * 0.0175), STEEL));
    parts.push(paint(disc(0.014, 0.004, 0, 0, side * 0.0185, 12), "#22262c"));
    for (let i = 0; i < 5; i++) { // holes make the turning visible
      const a = (i / 5) * 2 * Math.PI;
      parts.push(paint(disc(0.009, 0.003, 0.032 * Math.cos(a), 0.032 * Math.sin(a), side * 0.0185,
        10), "#22262c"));
    }
  }
  return join(parts);
}

/** Lifting plate with its top at height 0 and the column that carries it. */
const deckGeometry = () => join([
  paint(slab(0.42, 0.33, 0.04, -0.03, -0.006, 0.004, -0.05), "#4b535e"),
  paint(slab(0.12, 0.27, 0.02, -0.008, 0, 0.002, 0.06), RUBBER),
  paint(slab(0.12, 0.27, 0.02, -0.008, 0, 0.002, -0.16), RUBBER),
  paint(block(0.2, 0.13, 0.16, -0.05, -0.095, 0), STEEL),
]);

const puckGeometry = () => join([
  paint(new CylinderGeometry(0.034, 0.036, 0.022, 24).translate(0, 0.011, 0), "#12161c"),
  paint(new CylinderGeometry(0.0345, 0.0345, 0.004, 24).translate(0, 0.024, 0), "#87919d"),
  paint(block(0.012, 0.014, 0.004, 0.03, 0.012, 0.016), "#5b2330"),
]);

/** Soft round spot: dark below a robot, coloured for the light its ring throws on the floor. */
const spotTexture = (inner: number) => canvasTexture(128, 128, (ctx) => {
  const g = ctx.createRadialGradient(64, 64, inner, 64, 64, 64);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.45, "rgba(255,255,255,0.42)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
});

export interface RobotLook {
  /** Colour of the ring, already with its brightness. */
  ring: Color; dark: boolean; lift: number; pitch: number;
  /** Distance driven by each wheel, and the angle of the lidar. */
  left: number; right: number; spin: number;
}

const at = new Matrix4(), local = new Matrix4(), pos = new Vector3(), quat = new Quaternion();
const one = new Vector3(1, 1, 1), size = new Vector3(), tint = new Color();
const Y = new Vector3(0, 1, 0), Z = new Vector3(0, 0, 1);

/** A mesh for many copies of the same thing, empty at first. */
export function instanced(geometry: BufferGeometry, material: Material, count: number,
  shadow = false) {
  const mesh = new InstancedMesh(geometry, material, count);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.frustumCulled = false; // the instances are spread over the whole hall
  mesh.castShadow = shadow;
  mesh.receiveShadow = shadow;
  mesh.count = 0;
  return mesh;
}

export class RobotBatch {
  readonly group = new Group();
  /** Only for the mouse. Invisible objects are not drawn, but can still be hit. */
  readonly hits: InstancedMesh;
  private body; private glass; private ring; private lamps; private wheels; private deck;
  private puck; private shade; private glow;

  constructor(capacity: number) {
    const coat = new MeshStandardMaterial({ vertexColors: true, roughness: 0.42, metalness: 0.25 });
    const shiny = new MeshStandardMaterial({ vertexColors: true, roughness: 0.08, metalness: 0.4 });
    const light = () => new MeshBasicMaterial({ toneMapped: false });
    const floor = (inner: number, order: number) => {
      const material = new MeshBasicMaterial({
        map: spotTexture(inner), transparent: true, depthWrite: false, toneMapped: false,
      });
      const mesh = instanced(new PlaneGeometry(1, 1).rotateX(-Math.PI / 2), material, capacity);
      mesh.renderOrder = order;
      return mesh;
    };
    this.body = instanced(bodyGeometry(), coat, capacity, true);
    this.glass = instanced(glassGeometry(), shiny, capacity);
    this.ring = instanced(ringGeometry(), light(), capacity);
    const lamp = light();
    lamp.vertexColors = true;
    this.lamps = instanced(lampGeometry(), lamp, capacity);
    this.wheels = instanced(wheelGeometry(), coat, capacity * 2);
    this.deck = instanced(deckGeometry(), coat, capacity, true);
    this.puck = instanced(puckGeometry(), coat, capacity);
    this.shade = floor(8, 11);
    this.glow = floor(20, 12);
    (this.glow.material as MeshBasicMaterial).opacity = 0.5;
    (this.shade.material as MeshBasicMaterial).opacity = 0.75;
    this.group.add(this.shade, this.glow, this.body, this.glass, this.ring, this.lamps, this.wheels,
      this.deck, this.puck);
    this.hits = instanced(new CylinderGeometry(0.62, 0.62, 1.1, 10).translate(0, 0.55, 0),
      new MeshBasicMaterial(), capacity);
    this.hits.visible = false;
    this.hits.boundingSphere = new Sphere(new Vector3(), 200); // else frozen at the first positions
  }

  /** ``place`` is where the robot stands, without pitch. */
  set(i: number, place: Matrix4, look: RobotLook) {
    const { dark, ring, lift, pitch } = look;
    this.hits.setMatrixAt(i, place);
    this.shade.setMatrixAt(i, at.copy(place).multiply(
      local.compose(pos.set(0, 0.009, 0), quat.identity(), size.set(1.05, 1, 0.85))));
    this.shade.setColorAt(i, tint.setScalar(0.01));
    this.glow.setMatrixAt(i, at.copy(place).multiply(
      local.compose(pos.set(0, 0.012, 0), quat.identity(), size.set(1.6, 1, 1.4))));
    this.glow.setColorAt(i, ring);
    for (const side of [0, 1]) {
      const angle = -(side ? look.right : look.left) / WHEEL_RADIUS;
      this.wheels.setMatrixAt(2 * i + side, at.copy(place).multiply(local.compose(
        pos.set(0, WHEEL_RADIUS, side ? TRACK : -TRACK), quat.setFromAxisAngle(Z, angle), one)));
      this.wheels.setColorAt(2 * i + side, tint.setScalar(dark ? 0.4 : 1));
    }
    at.copy(place).multiply(local.compose(pos.set(0, 0, 0), quat.setFromAxisAngle(Z, pitch), one));
    tint.setScalar(dark ? 0.3 : 1);
    for (const mesh of [this.body, this.glass, this.ring, this.lamps]) mesh.setMatrixAt(i, at);
    this.body.setColorAt(i, tint);
    this.lamps.setColorAt(i, tint.setScalar(dark ? 0.05 : 1));
    this.ring.setColorAt(i, ring);
    this.deck.setMatrixAt(i, local.makeTranslation(0, lift, 0).premultiply(at));
    this.deck.setColorAt(i, tint.setScalar(dark ? 0.3 : 1));
    this.puck.setMatrixAt(i, local.compose(pos.set(0.232, 0.262, 0),
      quat.setFromAxisAngle(Y, look.spin), one).premultiply(at));
    this.puck.setColorAt(i, tint);
  }

  /** Call after the last ``set`` of a frame. */
  finish(count: number) {
    for (const mesh of [this.hits, ...this.meshes]) {
      mesh.count = mesh === this.wheels ? 2 * count : count;
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  }

  private get meshes() { return this.group.children as InstancedMesh[]; }
  dispose() { for (const mesh of [this.hits, ...this.meshes]) disposeMesh(mesh); }
}

export function disposeMesh(mesh: InstancedMesh) {
  const material = mesh.material as MeshBasicMaterial;
  material.map?.dispose();
  material.dispose();
  mesh.geometry.dispose();
  mesh.dispose();
}

/** Pale shell for the "Estimates" layer: where the robot believes to be. */
export function ghostBatch(capacity: number): InstancedMesh {
  const shell = slab(LENGTH + 0.07, WIDTH + 0.07, 0.15, 0.03, 0.31, 0.01);
  const mesh = instanced(shell, new MeshBasicMaterial({
    color: "#dcecff", transparent: true, opacity: 0.22, depthWrite: false, toneMapped: false,
  }), capacity);
  mesh.renderOrder = 40;
  return mesh;
}

// -- loads ---------------------------------------------------------------------------------------

const WOOD = ["#b08a5b", "#a27c4e", "#bb966a"];
export const PALLET_HEIGHT = 0.11;
/** Loads are modelled 0.8 x 0.6 m and drawn smaller, so that they stay inside the robot's circle of
 * 0.35 m. The simulator checks contacts with that circle, so nothing drawn may reach beyond it. */
const FIT = 0.7;

/** Half-size pallet, 0.8 x 0.6 m, standing on height 0. Loads use it scaled by ``FIT``. */
export function palletGeometry(): BufferGeometry {
  const parts: BufferGeometry[] = [];
  for (const z of [-0.25, 0, 0.25]) {
    parts.push(paint(block(0.8, 0.014, 0.08, 0, 0.007, z), WOOD[1]!));
    for (const x of [-0.35, 0, 0.35]) {
      parts.push(paint(block(0.1, 0.06, 0.08, x, 0.044, z), WOOD[0]!));
    }
  }
  for (let i = 0; i < 7; i++) {
    parts.push(paint(block(0.092, 0.018, 0.6, -0.354 + i * 0.118, 0.1, 0), WOOD[i % 3]!));
  }
  parts.push(paint(block(0.8, 0.016, 0.07, 0, 0.082, -0.25), WOOD[1]!));
  parts.push(paint(block(0.8, 0.016, 0.07, 0, 0.082, 0.25), WOOD[1]!));
  return join(parts);
}

/** Cardboard with tape, a paper label and worn edges. Tinted per carton. */
export const cartonTexture = () => canvasTexture(256, 256, (ctx) => {
  ctx.fillStyle = "#f3ece2";
  ctx.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 90; i++) { // faint corrugation
    ctx.fillStyle = `rgba(90, 60, 30, ${0.015 + 0.03 * ((i * 37) % 10) / 10})`;
    ctx.fillRect(0, (i * 71) % 256, 256, 1 + (i % 3));
  }
  ctx.fillStyle = "rgba(255, 250, 238, 0.65)";
  ctx.fillRect(0, 114, 256, 28);
  ctx.fillStyle = "rgba(70, 45, 20, 0.35)";
  ctx.fillRect(0, 127, 256, 2);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(164, 166, 62, 50);
  ctx.fillStyle = "#4a4a4a";
  for (let i = 0; i < 12; i++) ctx.fillRect(171 + i * 4, 174, 1 + (i * 7) % 3, 20);
  ctx.fillRect(171, 200, 36, 3);
  ctx.fillRect(171, 206, 24, 3);
  ctx.strokeStyle = "rgba(60, 35, 12, 0.5)";
  ctx.lineWidth = 7;
  ctx.strokeRect(0, 0, 256, 256);
});

type Carton = [x: number, y: number, z: number, l: number, h: number, w: number];
const grid = (nx: number, nz: number, y: number, h: number, l = 0.76, w = 0.56): Carton[] =>
  Array.from({ length: nx * nz }, (_, i) => [
    ((i % nx) + 0.5) * (l / nx) - l / 2, y, (Math.floor(i / nx) + 0.5) * (w / nz) - w / 2,
    l / nx - 0.008, h - 0.003, w / nz - 0.008]);
const STACKS: Carton[][] = [
  [...grid(2, 2, 0, 0.21), ...grid(2, 2, 0.21, 0.21)],
  [...grid(1, 1, 0, 0.34, 0.74, 0.54), [-0.14, 0.34, 0.06, 0.34, 0.17, 0.3],
    [0.17, 0.34, -0.08, 0.22, 0.13, 0.26]],
  [...grid(3, 1, 0, 0.3), ...grid(2, 1, 0.3, 0.17, 0.7, 0.44)],
  [...grid(2, 2, 0, 0.26), [-0.17, 0.26, 0, 0.36, 0.22, 0.5], [0.19, 0.26, -0.1, 0.3, 0.16, 0.28]],
  [...grid(2, 1, 0, 0.24), ...grid(3, 2, 0.24, 0.16)],
  [...grid(3, 2, 0, 0.18), ...grid(2, 2, 0.18, 0.2), [0.04, 0.38, 0.02, 0.36, 0.14, 0.26]],
];
export const CARTONS_MAX = 11;
const CARDBOARD = ["#d6b083", "#c9a070", "#dfbf95", "#c1966a", "#e6d9c2"].map((c) => new Color(c));

export function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  h ^= h >>> 13;
  return Math.imul(h, 0x5bd1e995) >>> 1;
}
/** Height of a job's load above the ground of its pallet. */
export const loadHeight = (job: string) => {
  const stack = STACKS[hash(job) % STACKS.length]!;
  return PALLET_HEIGHT + stack.reduce((top, c) => Math.max(top, c[1] + c[4]), 0);
};

/** Pallets with cartons. The same job always looks the same, on the floor and on a robot. */
export class LoadBatch {
  readonly group = new Group();
  private pallets: InstancedMesh; private cartons: InstancedMesh;

  constructor(private capacity: number) {
    this.pallets = instanced(palletGeometry().scale(FIT, 1, FIT),
      new MeshStandardMaterial({ vertexColors: true, roughness: 0.85 }), capacity, true);
    this.cartons = instanced(new BoxGeometry(1, 1, 1).translate(0, 0.5, 0),
      new MeshStandardMaterial({ map: cartonTexture(), roughness: 0.78 }),
      capacity * CARTONS_MAX, true);
    this.group.add(this.pallets, this.cartons);
  }

  clear() { this.pallets.count = this.cartons.count = 0; }

  /** ``place`` is the ground of the pallet. ``shade`` below 1 darkens the load. */
  add(place: Matrix4, job: string, shade = 1) {
    if (this.pallets.count >= this.capacity) return;
    this.pallets.setMatrixAt(this.pallets.count, place);
    this.pallets.setColorAt(this.pallets.count++, tint.setScalar(shade));
    const h = hash(job);
    STACKS[h % STACKS.length]!.forEach(([x, y, z, l, height, w], i) => {
      const n = this.cartons.count++;
      const turn = (((h >> (i % 12)) & 7) - 3.5) * 0.004; // nobody stacks perfectly
      local.compose(pos.set(FIT * x, PALLET_HEIGHT + y, FIT * z), quat.setFromAxisAngle(Y, turn),
        size.set(FIT * l, height, FIT * w));
      this.cartons.setMatrixAt(n, local.premultiply(place));
      const color = CARDBOARD[((h >> 6) + (i % 4 === 3 ? 1 : 0)) % CARDBOARD.length]!;
      this.cartons.setColorAt(n, tint.copy(color).multiplyScalar(shade));
    });
  }

  finish() {
    for (const mesh of [this.pallets, this.cartons]) {
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
  }
  dispose() { disposeMesh(this.pallets); disposeMesh(this.cartons); }
}

/** Steel stand on which a load waits outside a bay. */
export function standGeometry(): BufferGeometry {
  const steel = "#4d6f9c", parts: BufferGeometry[] = [];
  for (const z of [-0.28, 0.28]) {
    parts.push(paint(block(0.8, 0.03, 0.03, 0, STAND_HEIGHT - 0.015, z), steel));
    for (const x of [-0.385, 0.385]) {
      parts.push(paint(block(0.03, STAND_HEIGHT, 0.03, x, STAND_HEIGHT / 2, z), steel));
      parts.push(paint(block(0.06, 0.008, 0.06, x, 0.004, z), "#2b3440"));
    }
  }
  return join(parts).scale(FIT, 1, FIT);
}
