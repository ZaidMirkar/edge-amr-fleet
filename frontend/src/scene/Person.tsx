import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import {
  BufferAttribute, CapsuleGeometry, Color, CylinderGeometry, Group, LatheGeometry, Mesh,
  MeshStandardMaterial, SphereGeometry, Vector2,
} from "three";
import type { BufferGeometry } from "three";
import type { Layout } from "../api";
import { toWorld, useMotion } from "./frame";
import { Tag, labelOf } from "./labels";
import { join, paint, slab } from "./RobotModel";

const VEST = "#d8ee1c", BAND = "#e9edf0", SHIRT = "#3a4d69", TROUSERS = "#3a4356", SKIN = "#b98463";
const HIP = 0.9, THIGH = 0.43, SHIN = 0.4, SHOULDER = 1.42, UPPER = 0.29;
const STRIDE = 1.45; // metres per two steps

/** Limb hanging down from its joint at the origin. */
function limb(top: number, bottom: number, length: number, color: string) {
  const outline: Vector2[] = [];
  const cap = (radius: number, y: number, from: number) => {
    for (let i = 0; i <= 6; i++) {
      const a = from + (i / 6) * (Math.PI / 2);
      outline.push(new Vector2(Math.max(0.0001, radius * Math.cos(a)), y + radius * Math.sin(a)));
    }
  };
  cap(bottom, -length, -Math.PI / 2);
  cap(top, 0, 0);
  return [paint(new LatheGeometry(outline, 18), color)];
}

/** Colours a surface by height: used for the reflective bands of the vest. */
function bands(geometry: BufferGeometry, colorAt: (y: number) => string) {
  const painted = paint(geometry, "#ffffff");
  const p = painted.getAttribute("position"), c = painted.getAttribute("color") as BufferAttribute;
  const color = new Color();
  for (let i = 0; i < p.count; i += 3) {
    color.set(colorAt((p.getY(i) + p.getY(i + 1) + p.getY(i + 2)) / 3));
    for (let k = 0; k < 3; k++) c.setXYZ(i + k, color.r, color.g, color.b);
  }
  return painted;
}

function buildParts() {
  // Outline of the torso from the hips to the neck, flattened to a natural chest.
  const outline = [[0.001, 0.86], [0.13, 0.86], [0.164, 0.9], [0.166, 0.92], [0.174, 0.922],
    [0.172, 0.97], [0.166, 1.0], [0.163, 1.05], [0.166, 1.1], [0.174, 1.16], [0.184, 1.21],
    [0.192, 1.26], [0.202, 1.32], [0.212, 1.37], [0.21, 1.405], [0.188, 1.438], [0.12, 1.466],
    [0.066, 1.48], [0.052, 1.485], [0.05, 1.56]];
  const torso = bands(new LatheGeometry(outline.map(([r, y]) => new Vector2(r, y)), 28)
    .scale(0.68, 1, 1.02), (y) => {
    if (y < 0.922) return TROUSERS;
    if (y > 1.479) return SKIN;
    return (y > 1.0 && y < 1.05) || (y > 1.16 && y < 1.21) ? BAND : VEST;
  });
  const body = join([
    torso,
    paint(new SphereGeometry(0.1, 24, 18).scale(0.95, 1.18, 0.82).translate(0.012, 1.63, 0), SKIN),
    paint(new SphereGeometry(0.02, 10, 8).scale(1, 1.1, 0.8).translate(0.108, 1.615, 0), SKIN),
    // Short hair below the helmet.
    paint(new SphereGeometry(0.103, 24, 14, 0, 2 * Math.PI, 0.9, 1.05).scale(0.93, 1.1, 0.86)
      .translate(-0.014, 1.63, 0), "#2b211b"),
    // Helmet with brim.
    paint(new SphereGeometry(0.118, 24, 12, 0, 2 * Math.PI, 0, Math.PI / 2)
      .scale(1.04, 0.92, 0.94).translate(0.005, 1.66, 0), "#f2f4f6"),
    paint(new CylinderGeometry(0.124, 0.13, 0.012, 24).scale(1.12, 1, 0.95)
      .translate(0.018, 1.66, 0), "#dfe3e7"),
  ]);
  const boot = slab(0.27, 0.095, 0.045, 0, 0.085, 0.018, 0.05).translate(0, -SHIN - 0.07, 0);
  return {
    body,
    thigh: join(limb(0.086, 0.06, THIGH, TROUSERS)),
    shin: join([...limb(0.058, 0.045, SHIN, TROUSERS), paint(boot, "#1b1a1a")]),
    upper: join(limb(0.057, 0.044, UPPER, SHIRT)),
    fore: join([...limb(0.043, 0.032, 0.25, SHIRT),
      paint(new CapsuleGeometry(0.034, 0.07, 6, 12).scale(1, 1, 0.7).translate(0.005, -0.3, 0),
        "#33383f")]),
  };
}

/** Joints that move while walking. */
function buildFigure(parts: ReturnType<typeof buildParts>, material: MeshStandardMaterial) {
  const mesh = (g: BufferGeometry) => {
    const m = new Mesh(g, material);
    m.castShadow = true;
    return m;
  };
  const joint = (parent: Group, x: number, y: number, z: number, g: BufferGeometry) => {
    const group = new Group();
    group.position.set(x, y, z);
    group.add(mesh(g));
    parent.add(group);
    return group;
  };
  const root = new Group(), trunk = new Group();
  root.add(trunk);
  trunk.add(mesh(parts.body));
  const sides = [1, -1].map((s) => {
    const thigh = joint(root, 0, HIP, s * 0.088, parts.thigh);
    const upper = joint(trunk, 0, SHOULDER, s * 0.2, parts.upper);
    upper.rotation.x = -s * 0.09;
    return {
      thigh, shin: joint(thigh, 0, -THIGH, 0, parts.shin),
      upper, fore: joint(upper, 0, -UPPER, 0, parts.fore),
    };
  });
  return { root, trunk, sides };
}

/** Poses the figure. ``phase`` counts steps in radians, ``amount`` is 0 standing and 1 walking. */
function pose({ root, trunk, sides }: ReturnType<typeof buildFigure>, phase: number,
  amount: number) {
  sides.forEach((side, i) => {
    const a = phase + i * Math.PI;
    // Forward is +x, so a positive angle around z swings a hanging limb forward.
    side.thigh.rotation.z = amount * (0.44 * Math.sin(a) + 0.08);
    // The knee bends most while the leg swings forward.
    side.shin.rotation.z = -amount * (0.12 + 0.9 * Math.max(0, Math.cos(a)) ** 1.5) - 0.02;
    side.upper.rotation.z = -amount * 0.42 * Math.sin(a) - 0.02;
    side.fore.rotation.z = 0.16 + amount * (0.3 - 0.22 * Math.sin(a));
  });
  trunk.rotation.y = amount * 0.07 * Math.sin(phase);
  trunk.rotation.z = -0.035 * amount;
  // Lowest when both feet are on the ground, far apart.
  root.position.y = -amount * (0.022 + 0.022 * Math.cos(2 * phase + Math.PI));
}

/** People in the hall. */
export default function People({ layout, ids }: { layout: Layout; ids: string[] }) {
  const material = useMemo(
    () => new MeshStandardMaterial({ vertexColors: true, roughness: 0.75 }), []);
  const parts = useMemo(buildParts, []);
  useEffect(() => () => {
    material.dispose();
    for (const g of Object.values(parts)) g.dispose();
  }, [material, parts]);
  return <>{ids.map((id) => (
    <Person key={id} id={id} layout={layout} parts={parts} material={material} />
  ))}</>;
}

function Person({ id, layout, parts, material }: { id: string; layout: Layout;
  parts: ReturnType<typeof buildParts>; material: MeshStandardMaterial }) {
  const motion = useMotion();
  const group = useRef<Group>(null);
  const figure = useMemo(() => buildFigure(parts, material), [parts, material]);
  const walk = useRef({ x: NaN, y: 0, turn: 0, speed: 0, phase: 0 });
  useFrame((_, dt) => {
    const p = motion.person(id), g = group.current, w = walk.current;
    if (!p || !g) return;
    if (Number.isNaN(w.x)) Object.assign(w, { x: p.x, y: p.y, turn: p.theta });
    const step = Math.min(0.5, Math.hypot(p.x - w.x, p.y - w.y));
    w.x = p.x; w.y = p.y;
    const ease = 1 - Math.exp(-6 * Math.min(dt, 0.1));
    if (dt > 0) w.speed += ease * (step / dt - w.speed);
    w.turn += ease * Math.atan2(Math.sin(p.theta - w.turn), Math.cos(p.theta - w.turn));
    w.phase = (w.phase + (step / STRIDE) * 2 * Math.PI) % (2 * Math.PI);
    const [x, y, z] = toWorld(layout, p.x, p.y);
    g.position.set(x, y, z);
    g.rotation.y = w.turn;
    pose(figure, w.phase, Math.min(1, w.speed / 0.7));
  });
  return (
    <group ref={group}>
      <primitive object={figure.root} dispose={null} />
      <Tag label={labelOf({ text: id, dot: VEST })} px={20} position={[0, 1.95, 0]} />
    </group>
  );
}
