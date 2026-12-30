import { OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { ThreeEvent } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { ACESFilmicToneMapping, PerspectiveCamera, Spherical, Vector3 } from "three";
import type { OrbitControls as Controls } from "three-stdlib";
import type { Layout, Snapshot, XY } from "../api";
import type { Tools } from "../tools";
import Fleet from "./Fleet";
import { Motion, MotionContext, toMap, toWorld, useMotion } from "./frame";
import Overlays from "./Overlays";
import Warehouse from "./Warehouse";

export type View = "overview" | "follow" | "top";

interface Props {
  layout: Layout; snap: Snapshot; selected: string | null;
  onSelect: (id: string | null) => void; tools: Tools; view: View;
  /** Whether the side panels are open, so that the camera can centre on the free part. */
  left: boolean; right: boolean;
}

/** The 3D warehouse. Fills its parent element. */
export default function Scene3D({ layout, snap, selected, onSelect, tools, view, left, right }: Props) {
  const motion = useRef<Motion>(null);
  motion.current ??= new Motion();
  useEffect(() => motion.current!.push(snap), [snap]);
  const cell = (e: ThreeEvent<PointerEvent>): XY => {
    const [x, y] = toMap(layout, e.point.x, e.point.z);
    const limit = (v: number, max: number) => Math.min(max - 1, Math.max(0, Math.floor(v)));
    return [limit(x, layout.width), limit(y, layout.height)];
  };
  const shared = { layout, snap, selected, onSelect, tools };
  return (
    <Canvas shadows="percentage" dpr={[1, 1.75]} camera={{ fov: 38, near: 0.1, far: 250, position: [0, 26, 30] }}
      gl={{ antialias: true, powerPreference: "high-performance", toneMapping: ACESFilmicToneMapping,
        toneMappingExposure: 1.25 }}
      style={{ cursor: tools.tool === "select" ? "default" : "crosshair" }}
      onPointerMissed={() => tools.tool === "select" && onSelect(null)}
      role="img" aria-label="3D warehouse. The fleet panel lists the same robots as text.">
      <MotionContext.Provider value={motion.current}>
        <Warehouse layout={layout} />
        <Overlays {...shared} />
        <Fleet {...shared} />
        {/* Invisible floor that turns pointer positions into cells for the tools. */}
        {tools.tool !== "select" && <mesh rotation-x={-Math.PI / 2} position-y={0.02}
          onPointerDown={(e) => tools.press(cell(e))} onPointerMove={(e) => tools.move(cell(e))}
          onPointerUp={(e) => tools.release(cell(e))} onPointerLeave={tools.cancel}>
          <planeGeometry args={[layout.width, layout.height]} />
          <meshBasicMaterial transparent opacity={0} depthWrite={false} />
        </mesh>}
        <Camera layout={layout} view={view} selected={selected} drawing={tools.tool !== "select"}
          left={left} right={right} />
      </MotionContext.Provider>
    </Canvas>
  );
}

const POINT = new Vector3();
const OFFSET = new Vector3();
const BALL = new Spherical();
/** Directions of view: height angle from above, and turn around the hall, in radians. */
const ANGLES = {
  overview: { phi: 0.66, theta: 0.09 }, top: { phi: 0.0005, theta: 0 }, follow: { phi: 0.72, theta: 0.25 },
};

/** Distance from which the whole hall fits into the free part of the window. */
function fit(layout: Layout, view: "overview" | "top", width: number, height: number,
  free: { x: number; y: number }): number {
  const eye = new PerspectiveCamera(38, width / height, 0.1, 500);
  const { phi, theta } = ANGLES[view];
  const inside = (far: number) => {
    eye.position.setFromSphericalCoords(far, phi, theta);
    eye.lookAt(0, 0, 0);
    eye.updateMatrixWorld();
    for (const x of [-1, 1]) for (const z of [-1, 1]) for (const y of [0, 2.4]) {
      POINT.set(x * (layout.width / 2 + 1.4), y, z * (layout.height / 2 + 1.4)).project(eye);
      if (Math.abs(POINT.x) > free.x || Math.abs(POINT.y) > free.y) return false;
    }
    return true;
  };
  let near = 15, far = 200;
  while (far - near > 0.2) {
    const middle = (near + far) / 2;
    if (inside(middle)) far = middle; else near = middle;
  }
  return far;
}

const RACK_TOP = 2.6; // with a load on the top level

/** The flattest angle from which no rack hides a robot at x, y (map coordinates). */
function clearAngle(racks: Set<string>, x: number, y: number): number {
  const { phi, theta } = ANGLES.follow;
  // The first rack on the way from the robot to the camera sets how steep the view must be.
  for (let d = 0.4; d < RACK_TOP * Math.tan(phi); d += 0.1) {
    for (const side of [-0.3, 0, 0.3]) {
      const i = Math.floor(x + d * Math.sin(theta) + side), j = Math.floor(y - d * Math.cos(theta));
      if (racks.has(`${i},${j}`)) return Math.min(phi, Math.atan2(d, RACK_TOP));
    }
  }
  return phi;
}

function Camera({ layout, view, selected, drawing, left, right }: {
  layout: Layout; view: View; selected: string | null; drawing: boolean;
  left: boolean; right: boolean;
}) {
  const controls = useRef<Controls>(null);
  const { camera, size } = useThree();
  const motion = useMotion();
  const flight = useRef<{ far: number; phi: number; theta: number } | null>(null);
  const racks = useMemo(() => new Set(layout.racks.map((c) => c.join())), [layout]);
  const { width, height } = size;
  const wide = width >= 900; // on narrow windows the panels are drawers over the scene
  const l = wide && left ? (width >= 1536 ? 298 : 264) : 0;
  const r = wide && right ? (width >= 1536 ? 368 : 320) : 0;
  const top = 118, bottom = 104;

  useEffect(() => {
    // Moves the middle of the picture to the middle of the free part.
    (camera as PerspectiveCamera).setViewOffset(
      width, height, (r - l) / 2, (bottom - top) / 2, width, height);
    return () => (camera as PerspectiveCamera).clearViewOffset();
  }, [camera, width, height, l, r]);
  useEffect(() => {
    const free = { x: (width - l - r - 24) / width, y: (height - top - bottom) / height };
    const far = view === "follow" ? 8 : fit(layout, view, width, height, free);
    flight.current = { ...ANGLES[view], far };
  }, [view, layout, width, height, l, r]);

  useFrame((_, dt) => {
    const c = controls.current;
    if (!c) return;
    const ease = 1 - Math.exp(-4 * Math.min(dt, 0.1));
    const pose = view === "follow" && selected ? motion.robot(selected) : null;
    const goal = flight.current;
    if (pose || goal) {
      if (pose) POINT.set(...toWorld(layout, pose.x, pose.y, 0.4)); else POINT.set(0, 0, 0);
      POINT.sub(c.target).multiplyScalar(ease);
      c.target.add(POINT);
      camera.position.add(POINT);
    }
    if (goal) {
      if (pose) goal.phi = clearAngle(racks, pose.x, pose.y);
      BALL.setFromVector3(OFFSET.copy(camera.position).sub(c.target));
      const turn = Math.atan2(Math.sin(goal.theta - BALL.theta), Math.cos(goal.theta - BALL.theta));
      const rest = Math.abs(goal.far - BALL.radius) + 10 * Math.abs(goal.phi - BALL.phi)
        + 10 * Math.abs(turn) + (pose ? 0 : c.target.length());
      const step = rest < 0.02 ? 1 : ease;
      BALL.set(BALL.radius + step * (goal.far - BALL.radius),
        BALL.phi + step * (goal.phi - BALL.phi), BALL.theta + step * turn);
      camera.position.copy(c.target).add(OFFSET.setFromSpherical(BALL));
      if (step === 1 && !pose) flight.current = null;
    }
    c.update();
  });
  return (
    <OrbitControls ref={controls} makeDefault enableDamping enableRotate={!drawing}
      enablePan={!drawing} minDistance={2.5} maxDistance={140} maxPolarAngle={Math.PI / 2 - 0.06}
      onStart={() => { flight.current = null; }} />
  );
}
