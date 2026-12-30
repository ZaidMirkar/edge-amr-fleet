import {
  BoxGeometry, BufferAttribute, BufferGeometry, CanvasTexture, Color, Euler, InstancedMesh,
  Material, Matrix4, Mesh, Object3D, Quaternion, RepeatWrapping, SRGBColorSpace, Texture, Vector3,
} from "three";
import { useEffect, useMemo } from "react";

/** Building blocks shared by everything that never moves: seeded randomness, canvas textures and
 * two collectors that turn thousands of boxes or painted rectangles into one draw call each. */

/** Repeatable random numbers (mulberry32), so the hall looks the same after every reload. */
export function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Ctx = CanvasRenderingContext2D;

export function canvas(width: number, height: number, draw: (ctx: Ctx) => void) {
  const node = document.createElement("canvas");
  node.width = width;
  node.height = height;
  draw(node.getContext("2d")!);
  return node;
}

export function texture(source: HTMLCanvasElement, color = true, repeat = false): CanvasTexture {
  const t = new CanvasTexture(source);
  if (color) t.colorSpace = SRGBColorSpace;
  if (repeat) t.wrapS = t.wrapT = RepeatWrapping;
  t.anisotropy = 8;
  return t;
}

/** Soft cloudy noise: small random images, enlarged and layered. Grey values around ``mid``. */
export function clouds(ctx: Ctx, w: number, h: number, seed: number, steps: number[], alpha: number,
  mid = 128, spread = 90) {
  const random = seeded(seed);
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.imageSmoothingQuality = "high";
  for (const n of steps) {
    const rows = Math.max(2, Math.round((n * h) / w));
    const small = canvas(n, rows, (c) => {
      const image = c.createImageData(n, rows);
      for (let i = 0; i < image.data.length; i += 4) {
        const v = mid + (random() - 0.5) * 2 * spread;
        image.data.set([v, v, v, 255], i);
      }
      c.putImageData(image, 0, 0);
    });
    ctx.drawImage(small, 0, 0, w, h);
  }
  ctx.restore();
}

const unitBox = () => new BoxGeometry(1, 1, 1);

/** Collects boxes (or any repeated shape) and builds one InstancedMesh. */
export class Batch {
  private matrices: Matrix4[] = [];
  private colors: Color[] = [];
  private static q = new Quaternion();
  private static e = new Euler();

  add(at: [number, number, number], size: [number, number, number], color: string | Color = "#fff",
    turn: [number, number, number] = [0, 0, 0]) {
    const q = Batch.q.setFromEuler(Batch.e.set(...turn));
    this.matrices.push(new Matrix4().compose(new Vector3(...at), q, new Vector3(...size)));
    this.colors.push(new Color(color));
  }

  build(material: Material, options: { geometry?: BufferGeometry; cast?: boolean } = {}) {
    const n = this.matrices.length;
    const mesh = new InstancedMesh(options.geometry ?? unitBox(), material, Math.max(1, n));
    mesh.count = n;
    this.matrices.forEach((m, i) => mesh.setMatrixAt(i, m));
    this.colors.forEach((c, i) => mesh.setColorAt(i, c));
    mesh.castShadow = options.cast ?? true;
    mesh.receiveShadow = true;
    return mesh;
  }
}

export type Rect = [u0: number, v0: number, u1: number, v1: number];
type V3 = [number, number, number];

/** Collects flat rectangles (floor paint, signs) into one mesh. */
export class Quads {
  private p: number[] = [];
  private n: number[] = [];
  private uv: number[] = [];
  private c: number[] = [];
  private index: number[] = [];

  /** ``right`` and ``up`` are unit directions as seen by the reader. */
  add(at: V3, right: V3, up: V3, w: number, h: number, color = "#fff", rect: Rect = [0, 0, 1, 1]) {
    const r = new Vector3(...right), u = new Vector3(...up), n = r.clone().cross(u);
    const col = new Color(color), first = this.p.length / 3;
    for (const [a, b] of [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]] as const) {
      const v = new Vector3(...at).addScaledVector(r, a * w).addScaledVector(u, b * h);
      this.p.push(v.x, v.y, v.z);
      this.n.push(n.x, n.y, n.z);
      this.uv.push(a < 0 ? rect[0] : rect[2], b < 0 ? rect[1] : rect[3]);
      this.c.push(col.r, col.g, col.b);
    }
    this.index.push(first, first + 1, first + 2, first, first + 2, first + 3);
  }

  /** On the floor, readable from the south. ``angle`` turns it counterclockwise seen from above. */
  floor(x: number, z: number, w: number, h: number, color: string, rect?: Rect, angle = 0,
    y = 0.008) {
    const c = Math.cos(angle), s = Math.sin(angle);
    this.add([x, y, z], [c, 0, -s], [-s, 0, -c], w, h, color, rect);
  }

  build(material: Material) {
    const g = new BufferGeometry();
    const set = (name: string, data: number[], size: number) =>
      g.setAttribute(name, new BufferAttribute(new Float32Array(data), size));
    set("position", this.p, 3);
    set("normal", this.n, 3);
    set("uv", this.uv, 2);
    set("color", this.c, 3);
    g.setIndex(this.index);
    const mesh = new Mesh(g, material);
    mesh.receiveShadow = true;
    return mesh;
  }
}

/** Many small drawings in one texture. ``draw`` works in a tile of 256 x 128 pixels. */
export class Atlas {
  private static W = 256;
  private static H = 128;
  private cells = new Map<string, Rect>();
  readonly map: CanvasTexture;

  constructor(items: [key: string, draw: (ctx: Ctx, w: number, h: number) => void][]) {
    const { W, H } = Atlas, columns = 8, rows = Math.max(1, Math.ceil(items.length / columns));
    this.map = texture(canvas(columns * W, rows * H, (ctx) => items.forEach(([key, draw], i) => {
      const x = i % columns, y = Math.floor(i / columns);
      ctx.save();
      ctx.translate(x * W, y * H);
      ctx.beginPath();
      ctx.rect(0, 0, W, H);
      ctx.clip();
      draw(ctx, W, H);
      ctx.restore();
      this.cells.set(key, [x / columns, 1 - (y + 1) / rows, (x + 1) / columns, 1 - y / rows]);
    })));
  }

  rect(key: string): Rect { return this.cells.get(key) ?? [0, 0, 0, 0]; }
}

export function write(ctx: Ctx, text: string, x: number, y: number, size: number, color: string,
  align: CanvasTextAlign = "center") {
  ctx.font = `700 ${size}px "Helvetica Neue", Arial, sans-serif`;
  ctx.textAlign = align;
  ctx.textBaseline = "middle";
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
}

/** Builds an object once per input and frees its GPU memory afterwards. */
export function useBuilt<T, K>(build: (input: K) => T & Object3D, input: K): T & Object3D {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const object = useMemo(() => build(input), [input]);
  useEffect(() => () => release(object), [object]);
  return object;
}

function release(root: Object3D) {
  root.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    if (o instanceof InstancedMesh) o.dispose();
    o.geometry.dispose();
    for (const m of [o.material].flat() as Material[]) {
      for (const value of Object.values(m)) if (value instanceof Texture) value.dispose();
      m.dispose();
    }
  });
}
