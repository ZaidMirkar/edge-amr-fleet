import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import {
  CanvasTexture, ConeGeometry, CylinderGeometry, Group, LinearFilter, Matrix4,
  MeshStandardMaterial, Quaternion, RepeatWrapping, SRGBColorSpace, Vector3, Color,
} from "three";
import type { BufferGeometry, Mesh, MeshBasicMaterial } from "three";
import type { Layout, Snapshot, XY } from "../api";
import { clock } from "../look";
import { box } from "../tools";
import type { Tool, Tools } from "../tools";
import { CRITICAL, WARNING, toWorld } from "./frame";
import type { FleetProps } from "./Fleet";
import { Tag, canvasTexture, labelOf } from "./labels";
import Paths, { FLOOR, useQuads } from "./Paths";
import type { Quads } from "./Paths";
import {
  LoadBatch, block, disposeMesh, hash, instanced, join, paint, palletGeometry,
  standGeometry,
} from "./RobotModel";
import { spotFor } from "./shelf";

/** Everything that informs about the floor: paths, predicted conflicts, zones, heat, obstacles,
 * jobs and the preview of the map tools. */
export default function Overlays(props: FleetProps) {
  const { layout, snap, tools } = props;
  return <>
    {tools.layers.heat && <Heat layout={layout} snap={snap} />}
    <DeadZones layout={layout} snap={snap} />
    <Zones layout={layout} snap={snap} />
    <Obstacles layout={layout} snap={snap} />
    <Jobs layout={layout} snap={snap} />
    <Paths {...props} />
    {tools.layers.risk && <Risks layout={layout} snap={snap} />}
    <Drawing layout={layout} tools={tools} />
  </>;
}

interface Part { layout: Layout; snap: Snapshot }

/** The previous value for as long as the content stays the same. Snapshots repeat most of it. */
function useStable<T>(value: T): T {
  const text = JSON.stringify(value);
  return useMemo(() => value, [text]);
}

// -- congestion ----------------------------------------------------------------------------------

const HEAT = "46, 128, 255", FINE = 8; // pixels per cell of the smoothed picture

/** Recent traffic. The coarse cells are enlarged with smoothing, so that no squares show. */
function Heat({ layout, snap }: Part) {
  const { width, height } = layout;
  const paper = useMemo(() => {
    const [small, large] = [1, FINE].map((k) => {
      const canvas = document.createElement("canvas");
      canvas.width = width * k;
      canvas.height = height * k;
      return canvas;
    }) as [HTMLCanvasElement, HTMLCanvasElement];
    const texture = new CanvasTexture(large);
    texture.colorSpace = SRGBColorSpace;
    texture.minFilter = LinearFilter;
    texture.generateMipmaps = false;
    return { small, large, texture, drawn: -1 };
  }, [width, height]);
  useEffect(() => () => paper.texture.dispose(), [paper]);
  useEffect(() => {
    if (Math.abs(snap.time - paper.drawn) < 0.4) return; // changes slowly
    paper.drawn = snap.time;
    const cells = paper.small.getContext("2d")!, ctx = paper.large.getContext("2d")!;
    cells.clearRect(0, 0, width, height);
    for (const [x, y, h] of snap.heat) {
      cells.fillStyle = `rgba(${HEAT}, ${Math.min(0.85, 0.08 + h / 14)})`;
      cells.fillRect(x, height - 1 - y, 1, 1);
    }
    ctx.clearRect(0, 0, paper.large.width, paper.large.height);
    ctx.imageSmoothingQuality = "high";
    ctx.filter = "blur(2px)";
    ctx.drawImage(paper.small, 0, 0, paper.large.width, paper.large.height);
    paper.texture.needsUpdate = true;
  }, [snap, paper, width, height]);
  return (
    <mesh rotation-x={-Math.PI / 2} position-y={FLOOR.heat.y} renderOrder={FLOOR.heat.order}>
      <planeGeometry args={[width, height]} />
      <meshBasicMaterial map={paper.texture} transparent depthWrite={false} toneMapped={false}
        polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-4} />
    </mesh>
  );
}

// -- areas ---------------------------------------------------------------------------------------

const hatchTexture = () => repeating(canvasTexture(128, 128, (ctx) => {
  ctx.fillStyle = "rgba(255,255,255,0.22)";
  ctx.fillRect(0, 0, 128, 128);
  ctx.strokeStyle = "rgba(255,255,255,0.8)";
  ctx.lineWidth = 20;
  for (let i = -1; i < 3; i++) {
    ctx.beginPath(); ctx.moveTo(i * 64 - 10, 138); ctx.lineTo(i * 64 + 138, -10); ctx.stroke();
  }
}));

/** Barrier: opaque rail on top, fading towards the floor. */
const barrierTexture = () => repeating(canvasTexture(64, 128, (ctx) => {
  const g = ctx.createLinearGradient(0, 0, 0, 128);
  g.addColorStop(0, "rgba(255,255,255,0.34)");
  g.addColorStop(1, "rgba(255,255,255,0.06)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 128);
  ctx.fillStyle = "rgba(255,255,255,0.95)";
  ctx.fillRect(0, 0, 64, 6);
}));

/** Haze that gets denser towards the floor. Its top rows are solid and serve for the edges. */
const hazeTexture = () => repeating(canvasTexture(64, 128, (ctx) => {
  const g = ctx.createLinearGradient(0, 16, 0, 128);
  g.addColorStop(0, "rgba(255,255,255,0.3)");
  g.addColorStop(1, "rgba(255,255,255,0.75)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 16, 64, 112);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, 64, 14);
}));

/** Broken radio waves on the floor. */
const silenceTexture = () => repeating(canvasTexture(128, 128, (ctx) => {
  ctx.fillStyle = "rgba(255,255,255,0.55)";
  ctx.fillRect(0, 0, 128, 128);
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 5;
  ctx.setLineDash([12, 9]);
  for (const r of [16, 32, 48]) { ctx.beginPath(); ctx.arc(64, 64, r, 0, 7); ctx.stroke(); }
}));

function repeating(texture: CanvasTexture) {
  texture.wrapS = texture.wrapT = RepeatWrapping;
  return texture;
}

/** Upright rectangle above the line from a to b. */
function wall(quads: Quads, a: [number, number], b: [number, number], height: number, color: string,
  alpha = 1) {
  const u = Math.hypot(b[0] - a[0], b[1] - a[1]);
  quads.add([a[0], 0.02, a[1], a[0], height, a[1], b[0], height, b[1], b[0], 0.02, b[1]],
    [0, 0.01, 0, 0.99, u, 0.99, u, 0.01], color, alpha);
}

function middle(layout: Layout, cells: XY[]): [number, number, number] {
  const xs = cells.map((c) => c[0]), ys = cells.map((c) => c[1]);
  return toWorld(layout, (Math.min(...xs) + Math.max(...xs) + 1) / 2,
    (Math.min(...ys) + Math.max(...ys) + 1) / 2);
}

/** Areas robots may not enter. */
function Zones({ layout, snap }: Part) {
  const zones = useStable(snap.rules.zones);
  const floor = useQuads(256, FLOOR.zone.order, hatchTexture);
  const walls = useQuads(1024, 30, barrierTexture);
  useEffect(() => {
    floor.clear();
    walls.clear();
    for (const cells of Object.values(zones)) {
      const inside = new Set(cells.map((c) => c.join()));
      for (const [cx, cy] of cells) {
        const [x, , z] = toWorld(layout, cx, cy);
        floor.rect(x, z - 1, x + 1, z, FLOOR.zone.y, CRITICAL, 0.62, 1, 1);
        // A little inside the area, so that the barrier does not touch the racks beside it.
        const k = 0.03, x0 = x + k, x1 = x + 1 - k, z0 = z - 1 + k, z1 = z - k;
        const edge = (dx: number, dy: number, a: [number, number], b: [number, number]) => {
          if (!inside.has(`${cx + dx},${cy + dy}`)) wall(walls, a, b, 0.85, CRITICAL);
        };
        edge(-1, 0, [x0, z - 1], [x0, z]);
        edge(1, 0, [x1, z - 1], [x1, z]);
        edge(0, 1, [x, z0], [x + 1, z0]);
        edge(0, -1, [x, z1], [x + 1, z1]);
      }
    }
    floor.finish();
    walls.finish();
  }, [zones, layout, floor, walls]);
  return <>
    <primitive object={floor.mesh} dispose={null} />
    <primitive object={walls.mesh} dispose={null} />
    {Object.entries(zones).map(([name, cells]) => {
      const [x, , z] = middle(layout, cells);
      return <Tag key={name} position={[x, 1.15, z]} order={5} px={26}
        label={labelOf({ text: `No entry ${name}`, symbol: "–", tone: CRITICAL })} />;
    })}
  </>;
}

const DEAD_HEIGHT = 2.6, DEAD = "#3d4657", DEAD_EDGE = "#c3cddd";

/** Areas without radio reception. */
function DeadZones({ layout, snap }: Part) {
  const zones = useStable(snap.dead_zones);
  const floor = useQuads(32, FLOOR.dead.order, silenceTexture);
  const walls = useQuads(512, 31, hazeTexture);
  useEffect(() => {
    floor.clear();
    walls.clear();
    for (const [ax, ay, bx, by] of Object.values(zones)) {
      const [x0, , z1] = toWorld(layout, ax, ay), [x1, , z0] = toWorld(layout, bx, by);
      floor.rect(x0, z0, x1, z1, FLOOR.dead.y, DEAD, 0.6, (bx - ax) / 2, (by - ay) / 2);
      const y = DEAD_HEIGHT, e = 0.03, haze = [0, 0.8, 1, 0.8, 1, 0.8, 0, 0.8];
      walls.add([x0, y, z0, x1, y, z0, x1, y, z1, x0, y, z1], haze, DEAD, 0.6);
      const corners: [number, number][] = [[x0, z0], [x1, z0], [x1, z1], [x0, z1]];
      const solid = [0, 0.94, 0, 0.97, 1, 0.97, 1, 0.94];
      corners.forEach(([px, pz], i) => {
        const [qx, qz] = corners[(i + 1) % 4]!;
        walls.add([px, 0.02, pz, px, y, pz, qx, y, qz, qx, 0.02, qz],
          [0, 0.02, 0, 0.86, 1, 0.86, 1, 0.02], DEAD, 0.55);
        walls.add([px, y - e, pz, px, y + e, pz, qx, y + e, qz, qx, y - e, qz], solid, DEAD_EDGE,
          0.8);
        for (const [dx, dz] of [[e, 0], [0, e]] as const) { // a post in the corner
          walls.add([px - dx, 0.02, pz - dz, px - dx, y, pz - dz, px + dx, y, pz + dz,
            px + dx, 0.02, pz + dz], solid, DEAD_EDGE, 0.6);
        }
      });
    }
    floor.finish();
    walls.finish();
  }, [zones, layout, floor, walls]);
  return <>
    <primitive object={floor.mesh} dispose={null} />
    <primitive object={walls.mesh} dispose={null} />
    {Object.entries(zones).map(([name, [x0, y0, x1, y1]]) => (
      <Tag key={name} position={toWorld(layout, (x0 + x1) / 2, (y0 + y1) / 2, DEAD_HEIGHT + 0.1)}
        label={labelOf({ text: "no radio", symbol: "✕", tone: "#9aa6b8", note: name })} px={24} />
    ))}
  </>;
}

// -- obstacles -----------------------------------------------------------------------------------

const at = new Matrix4(), turn = new Quaternion(), spot = new Vector3();
const unit = new Vector3(1, 1, 1), UP = new Vector3(0, 1, 0), shade = new Color();

/** A pallet that fell over, with a second one below it. */
const fallenPallet = () => join([
  palletGeometry(),
  palletGeometry().rotateZ(0.42).rotateY(0.5).translate(0.1, 0.24, 0.03),
  paint(block(0.5, 0.018, 0.09, -0.1, 0.012, 0.37).rotateY(0.25), "#a27c4e"),
]).scale(0.85, 1, 0.85); // stays inside its cell

function crate() {
  const parts = [paint(block(0.66, 0.56, 0.66, 0, 0.31, 0), "#8d6b41")];
  for (const s of [1, -1]) {
    for (let i = 0; i < 4; i++) {
      const y = 0.1 + i * 0.14, color = i % 2 ? "#b08a5b" : "#a8814f";
      parts.push(paint(block(0.72, 0.125, 0.02, 0, y, s * 0.34), color));
      parts.push(paint(block(0.02, 0.125, 0.7, s * 0.34, y, 0), color));
      parts.push(paint(block(0.7, 0.02, 0.15, 0, 0.6, -0.26 + i * 0.173), color));
    }
    for (const x of [-0.31, 0.31]) {
      parts.push(paint(block(0.09, 0.58, 0.02, x, 0.31, s * 0.355), "#94713f"));
      parts.push(paint(block(0.02, 0.58, 0.09, s * 0.355, 0.31, x), "#94713f"));
    }
  }
  return join(parts);
}

function cones() {
  const parts: BufferGeometry[] = [];
  const cone = (x: number, z: number, fallen: boolean) => {
    const pieces = [
      paint(block(0.29, 0.025, 0.29, 0, 0.013, 0), "#23262b"),
      paint(new ConeGeometry(0.115, 0.5, 24).translate(0, 0.275, 0), "#ee5a1b"),
      paint(new CylinderGeometry(0.0495, 0.0725, 0.1, 24).translate(0, 0.27, 0), "#f1f3f5"),
      paint(new CylinderGeometry(0.0218, 0.0356, 0.06, 24).translate(0, 0.41, 0), "#f1f3f5"),
    ];
    for (const p of pieces) {
      if (fallen) p.rotateZ(-1.35).rotateY(0.6).translate(0, 0.14, 0);
      parts.push(p.translate(x, 0, z));
    }
  };
  cone(-0.2, -0.2, false);
  cone(0.24, -0.02, false);
  cone(-0.2, 0.24, true);
  return join(parts);
}

const frameTexture = () => canvasTexture(128, 128, (ctx) => {
  // Hazard tape around the cell.
  ctx.beginPath();
  ctx.rect(4, 4, 120, 120);
  ctx.rect(18, 18, 92, 92);
  ctx.clip("evenodd");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, 128, 128);
  ctx.strokeStyle = "#15120a";
  ctx.lineWidth = 9;
  for (let i = -8; i < 9; i++) {
    ctx.beginPath(); ctx.moveTo(i * 24, 128); ctx.lineTo(i * 24 + 128, 0); ctx.stroke();
  }
});

const dashTexture = () => canvasTexture(128, 128, (ctx) => {
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 6;
  ctx.setLineDash([17, 9]);
  ctx.strokeRect(14, 14, 100, 100);
});

/** Blocked cells. A robot's sensors have to find them: until then the obstacle is pale and its cell
 * unmarked, afterwards it is surrounded with hazard tape. */
function Obstacles({ layout, snap }: Part) {
  const blocked = useStable(snap.blocked), hazards = useStable(snap.hazards);
  const meshes = useMemo(() => {
    const wood = new MeshStandardMaterial({ vertexColors: true, roughness: 0.8 });
    return [fallenPallet(), crate(), cones()].map((g) => instanced(g, wood, 1024, true));
  }, []);
  useEffect(() => () => meshes.forEach(disposeMesh), [meshes]);
  const known = useQuads(1024, FLOOR.mark.order, frameTexture);
  const reported = useQuads(1024, FLOOR.mark.order, dashTexture);
  useEffect(() => {
    const found = new Set(hazards.map((c) => c.join()));
    const placed = new Set(blocked.map((c) => c.join()));
    known.clear();
    reported.clear();
    meshes.forEach((m) => { m.count = 0; });
    for (const [cx, cy] of blocked) {
      const h = hash(`${cx},${cy}`), mesh = meshes[h % 3]!;
      const seen = found.has(`${cx},${cy}`), [x, , z] = toWorld(layout, cx + 0.5, cy + 0.5);
      if (mesh.count >= 1024) continue;
      turn.setFromAxisAngle(UP, (((h >> 4) % 9) - 4) * 0.07 + (h & 8 ? Math.PI / 2 : 0));
      mesh.setMatrixAt(mesh.count, at.compose(spot.set(x, 0, z), turn, unit));
      mesh.setColorAt(mesh.count++, seen ? shade.set("#ffffff") : shade.set("#8d95a5"));
      if (seen) known.square(x, FLOOR.mark.y, z, 1, WARNING, 0.95);
    }
    for (const [cx, cy] of hazards) {
      if (placed.has(`${cx},${cy}`)) continue;
      const [x, , z] = toWorld(layout, cx + 0.5, cy + 0.5);
      reported.square(x, FLOOR.mark.y, z, 1, WARNING, 0.5);
    }
    for (const mesh of meshes) {
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    known.finish();
    reported.finish();
  }, [blocked, hazards, layout, meshes, known, reported]);
  return <>
    {[...meshes, known.mesh, reported.mesh].map((m) => (
      <primitive key={m.uuid} object={m} dispose={null} />))}
  </>;
}

// -- waiting jobs --------------------------------------------------------------------------------

interface Pickup { cell: XY; jobs: string[] }

const cornerTexture = () => canvasTexture(128, 128, (ctx) => {
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 8;
  for (const [x, y] of [[10, 10], [118, 10], [118, 118], [10, 118]] as const) {
    const dx = x < 64 ? 24 : -24, dy = y < 64 ? 24 : -24;
    ctx.beginPath(); ctx.moveTo(x + dx, y); ctx.lineTo(x, y); ctx.lineTo(x, y + dy); ctx.stroke();
  }
});

/** Loads that wait for a robot, on the shelf beside the lane or outside the bay. A mark on the
 * floor shows where the robot will stop. Jobs with the same pickup show one load and a count. */
function Jobs({ layout, snap }: Part) {
  const waiting = useStable(snap.tasks
    .filter((t) => t.status === "OPEN" || t.status === "ASSIGNED")
    .map((t) => [t.id, t.pickup] as const));
  const pickups = useMemo(() => {
    const cells = new Map<string, Pickup>();
    for (const [id, cell] of waiting) {
      const known = cells.get(cell.join());
      if (known) known.jobs.push(id); else cells.set(cell.join(), { cell, jobs: [id] });
    }
    return [...cells.values()];
  }, [waiting]);
  const capacity = 32 * Math.ceil((pickups.length + 1) / 32);
  return <>
    <Waiting key={capacity} {...{ layout, pickups, capacity }} />
    {pickups.map(({ cell, jobs }) => {
      const spot = spotFor(layout, cell);
      if (jobs.length < 2 && spot) return null;
      const [x, y, z] = spot?.at ?? toWorld(layout, cell[0] + 0.5, cell[1] + 0.5);
      return <Tag key={cell.join()} position={[x, y + 0.8, z]} px={19} far={34} order={-5}
        label={labelOf({ text: jobs.length > 1 ? `${jobs.length} jobs` : "pickup" })} />;
    })}
  </>;
}

function Waiting({ layout, pickups, capacity }:
  { layout: Layout; pickups: Pickup[]; capacity: number }) {
  const loads = useMemo(() => new LoadBatch(capacity), [capacity]);
  const steel = useMemo(() => instanced(standGeometry(), new MeshStandardMaterial({
    vertexColors: true, roughness: 0.45, metalness: 0.3 }), capacity, true), [capacity]);
  useEffect(() => () => { loads.dispose(); disposeMesh(steel); }, [loads, steel]);
  const marks = useQuads(capacity, FLOOR.mark.order, cornerTexture);
  useEffect(() => {
    loads.clear();
    marks.clear();
    steel.count = 0;
    for (const { cell, jobs } of pickups) {
      const [x, , z] = toWorld(layout, cell[0] + 0.5, cell[1] + 0.5);
      marks.square(x, FLOOR.mark.y, z, 0.98, "#ff9a5c", 0.75);
      const place = spotFor(layout, cell);
      if (!place) continue;
      turn.identity();
      loads.add(at.compose(spot.set(...place.at), turn, unit), jobs[0]!);
      if (place.kind === "dock") {
        steel.setMatrixAt(steel.count++, at.compose(spot.setY(0), turn, unit));
      }
    }
    loads.finish();
    marks.finish();
    steel.instanceMatrix.needsUpdate = true;
  }, [layout, pickups, loads, steel, marks]);
  return <>
    <primitive object={steel} dispose={null} />
    <primitive object={loads.group} dispose={null} />
    <primitive object={marks.mesh} dispose={null} />
  </>;
}

// -- predicted conflicts -------------------------------------------------------------------------

const riskTexture = () => canvasTexture(256, 256, (ctx) => {
  const g = ctx.createRadialGradient(128, 128, 30, 128, 128, 116);
  g.addColorStop(0, "rgba(255,255,255,0)");
  g.addColorStop(1, "rgba(255,255,255,0.4)");
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.arc(128, 128, 116, 0, 7); ctx.fill();
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 13;
  ctx.beginPath(); ctx.arc(128, 128, 114, 0, 7); ctx.stroke();
});

interface Risk { pair: string; x: number; y: number; t: number; risk: number }

/** One entry per pair of robots, as in the 2D map. */
function risksOf(snap: Snapshot): Risk[] {
  const found = new Map<string, Risk>();
  for (const r of snap.robots) {
    for (const [peer, x, y, t, risk] of r.conflicts) {
      const pair = [r.id, peer].sort().join();
      if (risk >= 0.2 && !found.has(pair)) found.set(pair, { pair, x, y, t, risk });
    }
  }
  return [...found.values()].sort((a, b) => a.t - b.t);
}

function Risks({ layout, snap }: Part) {
  const ring = useQuads(1, FLOOR.risk.order, riskTexture);
  useEffect(() => {
    ring.clear();
    ring.square(0, FLOOR.risk.y, 0, 1.66, CRITICAL);
    ring.finish();
  }, [ring]);
  return <>{risksOf(snap).map((r, i, all) => (
    // Of several conflicts at the same place only the earliest gets a label.
    <RiskRing key={r.pair} risk={r} layout={layout} ring={ring}
      quiet={all.slice(0, i).some((o) => Math.hypot(o.x - r.x, o.y - r.y) < 1.5)} />
  ))}</>;
}

function RiskRing({ risk, layout, ring, quiet }:
  { risk: Risk; layout: Layout; ring: Quads; quiet: boolean }) {
  const group = useRef<Group>(null), wave = useRef<Mesh>(null);
  const material = useMemo(() => ring.mesh.material.clone(), [ring]);
  const fading = useMemo(() => ring.mesh.material.clone(), [ring]);
  useEffect(() => () => { material.dispose(); fading.dispose(); }, [material, fading]);
  useFrame((state) => {
    const t = (state.clock.elapsedTime * 0.8) % 1;
    const strength = 0.35 + 0.65 * risk.risk;
    material.opacity = strength;
    fading.opacity = strength * 0.7 * (1 - t);
    wave.current?.scale.set(1 + 0.55 * t, 1, 1 + 0.55 * t);
  });
  const geometry = ring.mesh.geometry;
  return (
    <group ref={group} position={toWorld(layout, risk.x, risk.y)} dispose={null}>
      <mesh geometry={geometry} material={material as MeshBasicMaterial} renderOrder={7} />
      <mesh ref={wave} geometry={geometry} material={fading as MeshBasicMaterial} renderOrder={7} />
      {/* Hangs below the ring, because the robots' own labels are above. */}
      {!quiet && <Tag center-y={2.1} order={15} px={26} label={labelOf({
        text: `${clock(risk.t).replace(/^0:0?/, "")} s`, symbol: "!", tone: CRITICAL })} />}
    </group>
  );
}

// -- drawing -------------------------------------------------------------------------------------

const TOOL_HEX: Record<Tool, string> = {
  select: "#ffffff", block: WARNING, zone: CRITICAL, job: "#ff7a33", person: "#d8ee1c",
  dead: "#b9c4d4",
};

/** Shows what the active tool would do: the cell under the pointer, the rectangle or the line. */
function Drawing({ layout, tools }: { layout: Layout; tools: Tools }) {
  const { tool, from, over, dragging } = tools;
  const quads = useQuads(256, 60);
  // Also visible behind racks, because aisles are hidden from most sides.
  quads.mesh.material.depthTest = false;
  useEffect(() => {
    quads.clear();
    const color = TOOL_HEX[tool];
    if (tool !== "select" && over) {
      const [x0, y0, x1, y1] = box(dragging && from ? from : over, over);
      frame(quads, layout, x0, y0, x1 + 1, y1 + 1, color);
      if (from && !dragging) {
        frame(quads, layout, from[0], from[1], from[0] + 1, from[1] + 1, color);
        const way = tools.way ?? [];
        for (let i = 1; i < way.length; i++) line(quads, layout, way[i - 1]!, way[i]!, color);
      }
    }
    quads.finish();
  }, [quads, layout, tool, from, over, dragging, tools.way]);
  return <primitive object={quads.mesh} dispose={null} />;
}

function frame(quads: Quads, layout: Layout, ax: number, ay: number, bx: number, by: number,
  color: string) {
  const [x0, , z1] = toWorld(layout, ax, ay), [x1, , z0] = toWorld(layout, bx, by);
  const y = FLOOR.draw.y, w = 0.08;
  quads.rect(x0, z0, x1, z1, y, color, 0.28, 1, 1);
  quads.rect(x0, z0, x1, z0 + w, y, color, 1, 1, 1);
  quads.rect(x0, z1 - w, x1, z1, y, color, 1, 1, 1);
  quads.rect(x0, z0, x0 + w, z1, y, color, 1, 1, 1);
  quads.rect(x1 - w, z0, x1, z1, y, color, 1, 1, 1);
}

function line(quads: Quads, layout: Layout, a: XY, b: XY, color: string) {
  const [ax, , az] = toWorld(layout, a[0] + 0.5, a[1] + 0.5);
  const [bx, , bz] = toWorld(layout, b[0] + 0.5, b[1] + 0.5);
  const length = Math.hypot(bx - ax, bz - az);
  if (!length) return;
  const nx = (0.08 * (bz - az)) / length, nz = (-0.08 * (bx - ax)) / length, y = FLOOR.draw.y;
  quads.add([ax + nx, y, az + nz, bx + nx, y, bz + nz, bx - nx, y, bz - nz, ax - nx, y, az - nz],
    [0, 0, 1, 0, 1, 1, 0, 1], color);
}
