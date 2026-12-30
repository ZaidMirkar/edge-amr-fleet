import { useFrame, useThree } from "@react-three/fiber";
import type { ThreeEvent } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { Color, Group, Matrix4, Mesh, Quaternion, Vector3 } from "three";
import { standing } from "../api";
import type { Layout, Robot, Snapshot } from "../api";
import { markOf, roleOf } from "../look";
import type { Tools } from "../tools";
import { CRITICAL, ROLE_HEX, toWorld, useMotion } from "./frame";
import type { Motion } from "./frame";
import { MARK_HEX, Tag, canvasTexture, disposeLabels, labelOf } from "./labels";
import type { LabelSpec } from "./labels";
import { FLOOR, useQuads } from "./Paths";
import People from "./Person";
import {
  DECK_HIGH, DECK_LOW, LoadBatch, RobotBatch, TRACK, disposeMesh, ghostBatch,
  loadHeight,
} from "./RobotModel";
import type { RobotLook } from "./RobotModel";
import { spotFor } from "./shelf";

export interface FleetProps {
  layout: Layout; snap: Snapshot; selected: string | null;
  onSelect: (id: string | null) => void; tools: Tools;
}

/** What the picture remembers of a robot from one frame to the next. */
interface Body extends RobotLook {
  x: number; y: number; theta: number; v: number; a: number;
  load: string | null; aboard: number;    // 0: on the shelf, 1: on the robot
  shelf: Vector3 | null;                  // where the load came from, later where it goes
  off: { x: number; y: number };          // from the true position to the robot's own estimate
  place: Matrix4;
}

const fresh = (robot: Robot): Body => ({
  x: NaN, y: 0, theta: 0, v: 0, a: 0, load: robot.load, aboard: robot.load ? 1 : 0,
  shelf: null,
  lift: robot.load ? DECK_HIGH : DECK_LOW, pitch: 0, left: 0, right: 0, spin: 0,
  ring: new Color(ROLE_HEX[roleOf(robot)]), dark: false, off: { x: 0, y: 0 }, place: new Matrix4(),
});

/** Broken down: its lights are off. If that is not known, an unreachable robot counts as broken. */
const isDark = (robot: Robot) => robot.failed ?? robot.state === "OFFLINE";

const colors = Object.fromEntries(
  Object.entries(ROLE_HEX).map(([role, hex]) => [role, new Color(hex)]));
const RED = new Color(CRITICAL), OFF = new Color("#15181c");
const HANDOVER = 1.1; // seconds a load needs from the shelf to the robot or back
const goal = new Color(), scratch = new Matrix4(), scaled = new Matrix4();
const onRobot = new Vector3(), turned = new Quaternion(), size = new Vector3();
const straight = new Quaternion();

/** Colour of the light ring. Charging pulses, everything else is steady. */
function ringColor(robot: Robot, time: number): Color {
  if (isDark(robot)) return goal.copy(OFF);
  if (robot.state === "EMERGENCY_STOP") return goal.copy(RED).multiplyScalar(1.25);
  if (robot.state === "OFFLINE") return goal.copy(colors.idle!).multiplyScalar(0.3);
  const pulse = robot.phase === "charging" ? 0.75 + 0.5 * Math.sin(time * 2.6) : 1.15;
  return goal.copy(colors[roleOf(robot)]!).multiplyScalar(pulse);
}

/** Moves one robot's picture on by ``dt`` seconds. */
function advance(body: Body, robot: Robot, motion: Motion, dt: number, time: number) {
  const p = motion.robot(robot.id) ?? robot;
  const jump = Number.isNaN(body.x) || Math.hypot(p.x - body.x, p.y - body.y) > 1.5;
  if (jump) Object.assign(body, { x: p.x, y: p.y, theta: p.theta, v: 0, a: 0 });
  const forward = (p.x - body.x) * Math.cos(p.theta) + (p.y - body.y) * Math.sin(p.theta);
  const turn = Math.atan2(Math.sin(p.theta - body.theta), Math.cos(p.theta - body.theta));
  body.left += forward - turn * TRACK;
  body.right += forward + turn * TRACK;
  body.x = p.x; body.y = p.y; body.theta = p.theta;
  if (dt > 0) { // smoothed twice, since the speed between two snapshots is constant
    const v = body.v + (1 - Math.exp(-7 * dt)) * (forward / dt - body.v);
    body.a += (1 - Math.exp(-5 * dt)) * ((v - body.v) / dt - body.a);
    body.v = v;
  }
  body.pitch = Math.max(-0.028, Math.min(0.028, body.a * 0.014));
  body.dark = isDark(robot);
  if (!body.dark) body.spin = (body.spin + dt * 5) % (2 * Math.PI);
  body.ring.lerp(ringColor(robot, time), 1 - Math.exp(-8 * dt));
  if (robot.load && robot.load !== body.load) body.aboard = 0;
  if (robot.load) { body.load = robot.load; body.aboard = Math.min(1, body.aboard + dt / HANDOVER); }
  else if (body.aboard > 0) body.aboard = Math.max(0, body.aboard - dt / HANDOVER);
  if (body.aboard === 0) body.load = robot.load;
  const target = robot.load ? DECK_HIGH : DECK_LOW;
  if (!body.dark) body.lift += Math.sign(target - body.lift)
    * Math.min(Math.abs(target - body.lift), dt * 0.11);
}

/** Moves a load between robot and shelf: first up, then across. Without a shelf it fades in size. */
function handOver(place: Matrix4, body: Body) {
  const k = body.aboard * body.aboard * (3 - 2 * body.aboard);
  place.decompose(onRobot, turned, size);
  if (body.shelf) {
    const high = Math.max(onRobot.y, body.shelf.y) + 0.05, across = Math.min(1, k * 2);
    const x = body.shelf.x + across * (onRobot.x - body.shelf.x);
    const z = body.shelf.z + across * (onRobot.z - body.shelf.z);
    const y = k < 0.5 ? body.shelf.y + (high - body.shelf.y) * Math.min(1, k * 8)
      : high + (k * 2 - 1) * (onRobot.y - high);
    turned.slerp(straight, 1 - k);
    onRobot.set(x, y, z);
  } else size.setScalar(Math.max(0.01, k));
  place.compose(onRobot, turned, size);
}

/** Robots, their loads and people. */
export default function Fleet(props: FleetProps) {
  // Room for a few more robots than there are, so that adding one rarely starts over.
  const capacity = Math.ceil((props.snap.robots.length + 1) / 24) * 24;
  const people = props.snap.people.map((p) => p[0]);
  useEffect(() => disposeLabels, []);
  return <>
    <Robots key={capacity} {...props} capacity={capacity} />
    <People layout={props.layout} ids={people} />
  </>;
}

function Robots({ layout, snap, selected, onSelect, tools, capacity }:
  FleetProps & { capacity: number }) {
  const motion = useMotion();
  const canvas = useThree((s) => s.gl.domElement);
  const batch = useMemo(() => new RobotBatch(capacity), [capacity]);
  const loads = useMemo(() => new LoadBatch(capacity), [capacity]);
  const ghosts = useMemo(() => ghostBatch(capacity), [capacity]);
  useEffect(() => () => {
    batch.dispose(); loads.dispose(); disposeMesh(ghosts);
  }, [batch, loads, ghosts]);
  const bodies = useRef(new Map<string, Body>());
  const tags = useRef(new Map<string, Group>());
  const latest = useRef(snap);
  latest.current = snap;
  const stranded = new Set(snap.tasks.filter((t) => t.status === "STRANDED").map((t) => t.id));
  const twin = tools.layers.twin, selecting = tools.tool === "select";

  useFrame(({ clock }, delta) => {
    const dt = Math.min(delta, 0.1), { robots, tasks } = latest.current;
    loads.clear();
    robots.forEach((robot, i) => {
      let body = bodies.current.get(robot.id);
      if (!body) bodies.current.set(robot.id, body = fresh(robot));
      advance(body, robot, motion, dt, clock.elapsedTime);
      const [x, y, z] = toWorld(layout, body.x, body.y);
      body.place.makeRotationY(body.theta).setPosition(x, y, z);
      batch.set(i, body.place, body);
      let top = 0.34;
      if (body.load && body.aboard > 0) {
        scratch.multiplyMatrices(body.place, scaled.makeTranslation(0, body.lift, 0));
        const task = tasks.find((t) => t.id === body.load);
        if (task) {
          const spot = spotFor(layout, robot.load && body.aboard < 1 ? task.pickup : task.drop);
          body.shelf = spot && new Vector3(...spot.at);
        }
        if (body.aboard < 1) handOver(scratch, body);
        loads.add(scratch, body.load, body.dark ? 0.55 : 1);
        if (robot.load) top = body.lift + loadHeight(body.load);
      }
      tags.current.get(robot.id)?.position.set(x, top + 0.16, z);
      setGhost(body, robot, dt);
      const [gx, , gz] = toWorld(layout, body.x + body.off.x, body.y + body.off.y);
      ghosts.setMatrixAt(i, scratch.makeRotationY(robot.theta)
        .setPosition(gx, 0, gz));
    });
    batch.finish(robots.length);
    loads.finish();
    ghosts.count = robots.length;
    ghosts.instanceMatrix.needsUpdate = true;
  });

  useEffect(() => { // robots of an earlier run
    const ids = new Set(snap.robots.map((r) => r.id));
    for (const id of bodies.current.keys()) if (!ids.has(id)) bodies.current.delete(id);
  }, [snap.setup?.id, snap.robots.length]);
  useEffect(() => { if (!selecting) canvas.style.cursor = ""; }, [selecting, canvas]);

  const pick = (e: ThreeEvent<MouseEvent>, id: string | undefined) => {
    if (e.delta > 6 || !id) return; // the end of a camera movement
    e.stopPropagation();
    onSelect(id);
  };
  const hover = { onPointerOver: () => { canvas.style.cursor = "pointer"; },
    onPointerOut: () => { canvas.style.cursor = ""; } };
  return <>
    <primitive object={batch.group} dispose={null} />
    <primitive object={loads.group} dispose={null} />
    <primitive object={ghosts} visible={twin && snap.robots.some((r) => r.truth)} dispose={null} />
    {selecting && <primitive object={batch.hits} dispose={null} {...hover}
      onClick={(e: ThreeEvent<MouseEvent>) => pick(e, snap.robots[e.instanceId ?? -1]?.id)} />}
    {snap.robots.map((robot) => (
      <group key={robot.id} ref={(g) => {
        if (g) tags.current.set(robot.id, g); else tags.current.delete(robot.id);
      }}>
        <Tag label={labelOf(labelFor(robot, robot.id === selected, stranded))}
          order={robot.id === selected ? 20 : markOf(robot) ? 10 : 0}
          px={robot.id === selected ? 30 : 25}
          {...(selecting ? { ...hover,
            onClick: (e: ThreeEvent<MouseEvent>) => pick(e, robot.id) } : {})} />
      </group>
    ))}
    <SelectionRing bodies={bodies.current} id={selected} layout={layout} />
  </>;
}

/** The robot's own estimate relative to its true position. Taken from one snapshot, so that the delay of
 * the picture does not look like an error of the robot. */
function setGhost(body: Body, robot: Robot, dt: number) {
  const ease = 1 - Math.exp(-8 * dt), [x, y] = standing(robot);
  body.off.x += ease * (robot.x - x - body.off.x);
  body.off.y += ease * (robot.y - y - body.off.y);
}

function labelFor(robot: Robot, selected: boolean, strandedJobs: Set<string>): LabelSpec {
  const mark = markOf(robot);
  const stranded = robot.load && strandedJobs.has(robot.load) ? "stranded load" : undefined;
  return {
    text: robot.id, selected, note: stranded,
    ...(mark ? { symbol: mark.symbol, tone: MARK_HEX[mark.color] ?? CRITICAL }
      : { dot: ROLE_HEX[roleOf(robot)] }),
  };
}

const ringTexture = () => canvasTexture(256, 256, (ctx) => {
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 9;
  ctx.beginPath(); ctx.arc(128, 128, 104, 0, 7); ctx.stroke();
  ctx.lineWidth = 7;
  ctx.globalAlpha = 0.7;
  for (let i = 0; i < 4; i++) {
    ctx.beginPath(); ctx.arc(128, 128, 120, i * Math.PI / 2 + 0.35, i * Math.PI / 2 + 1.2);
    ctx.stroke();
  }
});

function SelectionRing({ bodies, id, layout }:
  { bodies: Map<string, Body>; id: string | null; layout: Layout }) {
  const quads = useQuads(1, FLOOR.draw.order, ringTexture);
  const ref = useRef<Mesh>(null);
  useEffect(() => {
    quads.clear();
    quads.square(0, FLOOR.draw.y, 0, 1.5, "#ffffff");
    quads.finish();
  }, [quads]);
  useFrame(({ clock }) => {
    const mesh = ref.current, body = id ? bodies.get(id) : undefined;
    if (!mesh) return;
    mesh.visible = !!body;
    if (!body) return;
    mesh.position.set(...toWorld(layout, body.x, body.y));
    mesh.rotation.y = clock.elapsedTime * 0.5;
  });
  return <primitive ref={ref} object={quads.mesh} dispose={null} />;
}
