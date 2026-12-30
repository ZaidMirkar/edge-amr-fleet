import { useFrame } from "@react-three/fiber";
import type { ThreeElements } from "@react-three/fiber";
import { createElement, useRef } from "react";
import {
  CanvasTexture, LinearFilter, LinearMipmapLinearFilter, SRGBColorSpace, Vector3,
} from "three";
import type { PerspectiveCamera, Sprite, Texture } from "three";
import { CRITICAL, WARNING } from "./frame";

/** A canvas as a texture. Everything written or patterned in the scene is drawn on the spot,
 * because the system must run without internet. */
export function canvasTexture(width: number, height: number,
  paint: (ctx: CanvasRenderingContext2D) => void): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  paint(canvas.getContext("2d")!);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.magFilter = LinearFilter;
  texture.anisotropy = 4;
  return texture;
}

export interface LabelSpec {
  text: string;
  /** Symbol in a coloured disc in front of the text. */
  symbol?: string; tone?: string;
  /** Small dot in front of the text, if there is no symbol. */
  dot?: string;
  /** Second, quieter text behind the first. */
  note?: string;
  selected?: boolean;
}
export interface Label { texture: Texture; aspect: number }

const cache = new Map<string, Label>();
const H = 80, FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";

/** The CSS colours of the marks in look.ts, as fixed colours for the dark scene. */
export const MARK_HEX: Record<string, string> = {
  "var(--critical)": CRITICAL, "var(--serious)": "#ff9a5c", "var(--warning)": WARNING,
};

/** The same label is drawn only once. */
export function labelOf(spec: LabelSpec): Label {
  const key = JSON.stringify(spec);
  let label = cache.get(key);
  if (!label) cache.set(key, label = drawLabel(spec));
  return label;
}

/** Frees the graphics memory. Labels still in use are uploaded again by themselves. */
export function disposeLabels() {
  for (const { texture } of cache.values()) texture.dispose();
  cache.clear();
}

function drawLabel({ text, symbol, tone = "#fff", dot, note, selected }: LabelSpec): Label {
  const measure = document.createElement("canvas").getContext("2d")!;
  const main = `650 40px ${FONT}`, small = `500 32px ${FONT}`;
  measure.font = main;
  const textWidth = measure.measureText(text).width;
  measure.font = small;
  const noteWidth = note ? measure.measureText(note).width + 14 : 0;
  const lead = symbol ? 58 : dot ? 32 : 0;
  const width = Math.ceil(textWidth + noteWidth + lead + (symbol ? 38 : 48));
  const texture = canvasTexture(width, H, (ctx) => {
    ctx.beginPath();
    ctx.roundRect(5, 7, width - 10, H - 14, 33);
    ctx.fillStyle = selected ? "#f4f8ff" : "rgba(12, 17, 25, 0.86)";
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = symbol ? tone : selected ? "#ffffff" : "rgba(190, 210, 235, 0.3)";
    ctx.stroke();
    ctx.textBaseline = "middle";
    let x = symbol ? 14 : 24;
    if (symbol) { drawMark(ctx, symbol, tone, x + 26); x += lead; }
    else if (dot) {
      ctx.fillStyle = dot;
      ctx.beginPath(); ctx.arc(x + 9, H / 2, 10, 0, 7); ctx.fill();
      x += lead;
    }
    ctx.font = main;
    ctx.fillStyle = selected ? "#0d1420" : "#f2f6fb";
    ctx.fillText(text, x, H / 2 + 2);
    if (!note) return;
    ctx.font = small;
    ctx.fillStyle = selected ? "#42516a" : "#b4c0d0";
    ctx.fillText(note, x + textWidth + 14, H / 2 + 3);
  });
  return { texture, aspect: width / H };
}

/** Symbols are drawn as shapes, since fonts differ in how they place such characters. */
function drawMark(ctx: CanvasRenderingContext2D, symbol: string, tone: string, x: number) {
  const y = H / 2, ink = tone === CRITICAL ? "#ffffff" : "#14110a";
  ctx.fillStyle = tone;
  ctx.beginPath(); ctx.arc(x, y, 25, 0, 7); ctx.fill();
  ctx.fillStyle = ctx.strokeStyle = ink;
  ctx.lineWidth = 7;
  ctx.lineCap = "round";
  const line = (x0: number, y0: number, x1: number, y1: number) => {
    ctx.beginPath(); ctx.moveTo(x + x0, y + y0); ctx.lineTo(x + x1, y + y1); ctx.stroke();
  };
  if (symbol === "✕") { line(-9, -9, 9, 9); line(9, -9, -9, 9); }
  else if (symbol === "■") ctx.fillRect(x - 10, y - 10, 20, 20);
  else if (symbol === "–") line(-12, 0, 12, 0);
  else if (symbol === "…") {
    for (const dx of [-12, 0, 12]) {
      ctx.beginPath(); ctx.arc(x + dx, y, 4.5, 0, 7); ctx.fill();
    }
  } else {
    line(0, -13, 0, 3);
    ctx.beginPath(); ctx.arc(x, y + 13, 4.5, 0, 7); ctx.fill();
  }
}

type TagProps = Omit<ThreeElements["sprite"], "scale" | "ref"> & {
  label: Label;
  /** Height on screen in pixels. Close labels are a little larger, distant ones smaller. */
  px?: number;
  /** Hidden from further away than this, in metres. */
  far?: number;
  /** Labels with a higher order are drawn over the others. */
  order?: number;
};
const place = new Vector3();

/** A label that always faces the viewer and stays readable at any distance. */
export function Tag({ label, px = 25, far = Infinity, order = 0, ...rest }: TagProps) {
  const ref = useRef<Sprite>(null);
  useFrame(({ camera, size }) => {
    const sprite = ref.current;
    if (!sprite) return;
    const distance = place.setFromMatrixPosition(sprite.matrixWorld).distanceTo(camera.position);
    const near = Math.min(1.12, Math.max(0.82, 1.16 - distance / 130));
    const tan = Math.tan(((camera as PerspectiveCamera).fov * Math.PI) / 360);
    const height = distance > far ? 0.00001 : (px * near * 2 * tan) / size.height;
    sprite.scale.set(height * label.aspect, height, 1);
  });
  // createElement, because this file holds no JSX. Drawn over everything: a robot between two racks
  // must still be found from any side.
  return createElement("sprite", { ref, renderOrder: 100 + order, "center-y": 0, ...rest },
    createElement("spriteMaterial", {
      key: label.texture.uuid, map: label.texture, sizeAttenuation: false, depthTest: false,
      depthWrite: false, toneMapped: false, fog: false, transparent: true, dispose: null,
    }));
}
