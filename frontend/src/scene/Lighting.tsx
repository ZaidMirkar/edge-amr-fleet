import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import {
  BackSide, BoxGeometry, Color, DirectionalLight, Fog, Mesh, MeshBasicMaterial, PMREMGenerator,
  Scene,
} from "three";
import type { Layout } from "../api";

export const BACKGROUND = "#101823";

/** Hall light: one shadow-casting key light, soft fills, and reflections of ceiling lamps. */
export default function Lighting({ layout }: { layout: Layout }) {
  useSurroundings();
  return (
    <>
      <hemisphereLight args={["#cfe2ff", "#3a3a3c", 0.55]} />
      <KeyLight layout={layout} />
      {/* Warm light without shadow, from the side of the overview camera. */}
      <directionalLight position={[18, 12, 16]} intensity={0.55} color="#ffc894" />
    </>
  );
}

function KeyLight({ layout }: { layout: Layout }) {
  const light = useRef<DirectionalLight>(null);
  const w = layout.width / 2 + 1.6, h = layout.height / 2 + 1.6;
  useEffect(() => {
    // "Up" along the hall's short side makes the shadow map fit the hall without waste.
    light.current?.shadow.camera.up.set(0, 0, -1);
  }, []);
  return (
    <directionalLight ref={light} position={[-6, 28, 9]} intensity={1.9} color="#f1f6ff" castShadow
      shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={0.05}
      shadow-radius={3}>
      <orthographicCamera attach="shadow-camera" args={[-w, w, h, -h, 12, 42]} />
    </directionalLight>
  );
}

/** Background, fog and a generated environment map (a dark hall with lamp rows). */
function useSurroundings() {
  const { gl, scene } = useThree();
  useEffect(() => {
    const generator = new PMREMGenerator(gl);
    const room = lampRoom();
    const target = generator.fromScene(room, 0.02);
    scene.environment = target.texture;
    scene.environmentIntensity = 0.55;
    scene.background = new Color(BACKGROUND);
    scene.fog = new Fog(BACKGROUND, 48, 130);
    room.traverse((o) => {
      if (o instanceof Mesh) { o.geometry.dispose(); (o.material as MeshBasicMaterial).dispose(); }
    });
    generator.dispose();
    return () => {
      scene.environment = null;
      scene.background = null;
      scene.fog = null;
      target.dispose();
    };
  }, [gl, scene]);
}

function lampRoom(): Scene {
  const room = new Scene();
  const box = (size: [number, number, number], at: [number, number, number], color: string,
    k: number, inside = false) => {
    const material = new MeshBasicMaterial({ color: new Color(color).multiplyScalar(k) });
    if (inside) material.side = BackSide;
    const mesh = new Mesh(new BoxGeometry(...size), material);
    mesh.position.set(...at);
    room.add(mesh);
  };
  box([40, 12, 28], [0, 4, 0], "#5c6c80", 0.55, true);
  box([39, 0.1, 27], [0, -1.9, 0], "#77736c", 0.4);
  for (let x = -15; x <= 15; x += 6) box([0.7, 0.1, 22], [x, 9, 0], "#eaf3ff", 14);
  box([10, 3, 0.1], [8, 2, 13.8], "#ffb877", 3);
  return room;
}

/** Keeps an object visible only while the camera is on its inner side: a wall that never hides the
 * floor. ``axis`` and ``side`` name the wall, ``at`` is its distance from the middle. */
export function useCutaway<T extends { visible: boolean }>(axis: "x" | "z", side: number,
  at: number) {
  const ref = useRef<T>(null);
  useFrame(({ camera }) => {
    if (ref.current) ref.current.visible = camera.position[axis] * side < at - 0.05;
  });
  return ref;
}
