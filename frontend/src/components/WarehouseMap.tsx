import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { standing } from "../api";
import type { Layout, Robot, Snapshot } from "../api";
import { ROLE_LABELS, clock, markOf, roleOf, stateLabel } from "../look";
import type { Role } from "../look";
import { box } from "../tools";
import type { Layer, Tools } from "../tools";

interface Props {
  layout: Layout; snap: Snapshot; selected: string | null;
  onSelect: (id: string | null) => void; tools: Tools;
  /** Whether there is room for the legend. */
  legend: boolean;
}

/** Plain 2D view, for computers without WebGL and for exact reading of positions. */
export default function WarehouseMap({ layout, snap, selected, onSelect, tools, legend }: Props) {
  const { tool, layers, from, over, dragging } = tools;
  const canvas = useRef<HTMLCanvasElement>(null);
  const [area, setArea] = useState<[number, number]>([800, 500]);
  const [tip, setTip] = useState<{ x: number; y: number; robot: Robot } | null>(null);
  // As large as fits, whatever the shape of the space between the panels.
  const scale = Math.max(1, Math.min(area[0] / layout.width, area[1] / layout.height));
  const width = scale * layout.width;
  const height = scale * layout.height;

  useEffect(() => {
    const space = canvas.current?.parentElement?.parentElement;
    if (!space) return;
    const observer = new ResizeObserver(() => setArea([space.clientWidth, space.clientHeight]));
    observer.observe(space);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const ratio = window.devicePixelRatio || 1;
    const node = canvas.current;
    const ctx = node?.getContext("2d");
    if (!node || !ctx) return;
    if (node.width !== Math.round(width * ratio) || node.height !== Math.round(height * ratio)) {
      node.width = Math.round(width * ratio);
      node.height = Math.round(height * ratio);
    }
    ctx.setTransform(ratio * scale, 0, 0, -ratio * scale, 0, ratio * height); // metres, y upwards
    draw(ctx, layout, snap, layers, selected, scale);
    if (from && over) {
      ctx.strokeStyle = color("--ink");
      ctx.lineWidth = 2 / scale;
      if (dragging) {
        const [x0, y0, x1, y1] = box(from, over);
        ctx.strokeRect(x0, y0, x1 - x0 + 1, y1 - y0 + 1);
      } else {
        ctx.beginPath();
        for (const [x, y] of tools.way ?? []) ctx.lineTo(x + 0.5, y + 0.5);
        ctx.stroke();
      }
    }
  });

  const cellAt = (e: PointerEvent): { cell: [number, number]; x: number; y: number } => {
    const area = canvas.current!.getBoundingClientRect();
    const x = (e.clientX - area.left) / scale;
    const y = layout.height - (e.clientY - area.top) / scale;
    const limit = (v: number, max: number) => Math.min(max - 1, Math.max(0, Math.floor(v)));
    return { cell: [limit(x, layout.width), limit(y, layout.height)], x, y };
  };
  const robotAt = (x: number, y: number) =>
    snap.robots.find((r) => Math.hypot(standing(r)[0] - x, standing(r)[1] - y) < 0.7);

  const down = (e: PointerEvent) => {
    const { cell, x, y } = cellAt(e);
    if (tool === "select") onSelect(robotAt(x, y)?.id ?? null);
    else tools.press(cell);
  };
  const move = (e: PointerEvent) => {
    const { cell, x, y } = cellAt(e);
    tools.move(cell);
    const robot = robotAt(x, y);
    setTip(robot ? { x: x * scale, y: height - y * scale, robot } : null);
  };

  return (
    <section className="panel pointer-events-auto p-2.5 min-w-0 flex-1 min-h-0 w-full flex
      flex-col">
      <div className="flex-1 min-h-0 overflow-hidden grid place-items-center">
      <div className="relative">
        <canvas ref={canvas} role="img" style={{ width, height, display: "block",
            touchAction: tool === "select" ? "auto" : "none" }}
          aria-label="Warehouse map. The fleet panel lists the same robots as text."
          className={tool === "select" ? "" : "cursor-crosshair"} onPointerDown={down}
          onPointerMove={move} onPointerUp={(e) => tools.release(cellAt(e).cell)}
          onPointerLeave={() => { setTip(null); tools.cancel(); }} />
        {tip && !from && (
          <div className="panel solid absolute px-2 py-1 pointer-events-none shadow-md
            whitespace-nowrap"
            style={{ left: Math.min(tip.x + 12, width - 190), top: Math.max(0, tip.y - 44) }}>
            <b>{tip.robot.id}</b> {stateLabel(tip.robot.state)}<br />
            {tip.robot.task ?? "no job"}, battery {Math.round(100 * tip.robot.battery)}%
          </div>
        )}
      </div>
      </div>
      {legend && <Legend layers={layers} />}
    </section>
  );
}

function Legend({ layers }: { layers: Record<Layer, boolean> }) {
  const dot = (c: string) =>
    <span aria-hidden className="size-2.5 rounded-full inline-block" style={{ background: c }} />;
  const item = "flex items-center gap-1.5";
  return (
    <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 mt-2 text-muted text-[12px]">
      {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
        <span key={r} className={item}>{dot(`var(--${r})`)}{ROLE_LABELS[r]}</span>
      ))}
      <span className={item}><b className="text-ink">✕</b> Blocked cell</span>
      <span className={item}><span aria-hidden className="size-3 inline-block border-2 border-dashed"
        style={{ borderColor: "var(--critical)" }} />Restricted zone</span>
      <span className={item}><b className="text-ink">D</b> Drop <b className="text-ink">L</b> Loading{" "}
        <b className="text-ink">⚡</b> Charger</span>
      {layers.risk && <span className={item}><span aria-hidden
        className="size-3 rounded-full inline-block border-2"
        style={{ borderColor: "var(--critical)" }} />Possible collision, time until then</span>}
      {layers.heat && <span className={item}>
        <span aria-hidden className="h-2.5 w-16 inline-block rounded" style={{
          background: "linear-gradient(90deg, rgba(var(--heat),.08), rgba(var(--heat),.85))" }} />
        Little to much recent traffic</span>}
    </div>
  );
}

const colors = new Map<string, string>();
/** CSS variables for the canvas. There is one theme, so each has to be looked up only once. */
function color(name: string): string {
  let value = colors.get(name);
  if (!value) {
    value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    colors.set(name, value);
  }
  return value;
}

/** Text is drawn unflipped although the map's y axis points up. */
function write(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, size: number,
  fill: string, weight = 600) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(1, -1);
  ctx.font = `${weight} ${size}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = fill;
  ctx.fillText(text, 0, 0);
  ctx.restore();
}

function draw(ctx: CanvasRenderingContext2D, layout: Layout, snap: Snapshot,
  layers: Record<Layer, boolean>, selected: string | null, scale: number) {
  const px = 1 / scale;
  const ink = color("--ink"), muted = color("--muted"), surface = color("--surface");
  ctx.fillStyle = color("--floor");
  ctx.fillRect(0, 0, layout.width, layout.height);
  if (layers.heat) {
    for (const [x, y, h] of snap.heat) {
      ctx.fillStyle = `rgba(${color("--heat")}, ${Math.min(0.85, 0.08 + h / 14)})`;
      ctx.fillRect(x, y, 1, 1);
    }
  }
  ctx.fillStyle = color("--rack");
  for (const [x, y] of layout.racks) ctx.fillRect(x, y, 1, 1);
  ctx.strokeStyle = color("--axis");
  ctx.lineWidth = px;
  for (const s of layout.stations) {
    ctx.strokeRect(s.x + 0.08, s.y + 0.08, 0.84, 0.84);
    const sign = { DROP: "D", LOADING: "L", CHARGER: "⚡", PARKING: "" }[s.kind];
    if (sign) write(ctx, sign, s.x + 0.5, s.y + 0.5, 0.55, muted);
  }

  ctx.setLineDash([0.3, 0.2]);
  ctx.lineWidth = 2 * px;
  for (const [name, cells] of Object.entries(snap.rules.zones)) {
    const xs = cells.map((c) => c[0]), ys = cells.map((c) => c[1]);
    const x0 = Math.min(...xs), y1 = Math.max(...ys) + 1;
    ctx.strokeStyle = color("--critical");
    ctx.strokeRect(x0, Math.min(...ys), Math.max(...xs) + 1 - x0, y1 - Math.min(...ys));
    write(ctx, `No entry ${name}`, (x0 + Math.max(...xs) + 1) / 2, y1 + 0.35, 0.55, ink);
  }
  for (const [x0, y0, x1, y1] of Object.values(snap.dead_zones)) {
    ctx.strokeStyle = muted;
    ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
    write(ctx, "no radio", (x0 + x1) / 2, (y0 + y1) / 2, 0.55, muted);
  }
  ctx.setLineDash([]);

  const known = new Set(snap.hazards.map((c) => c.join()));
  for (const [x, y] of snap.blocked) {
    write(ctx, "✕", x + 0.5, y + 0.5, 0.95, known.has(`${x},${y}`) ? ink : muted, 800);
  }
  const placed = new Set(snap.blocked.map((c) => c.join()));
  ctx.strokeStyle = muted; // reported by robots, but not a placed obstacle: a person or a robot
  for (const [x, y] of snap.hazards) {
    if (!placed.has(`${x},${y}`)) ctx.strokeRect(x + 0.1, y + 0.1, 0.8, 0.8);
  }
  for (const t of snap.tasks) {
    if (t.status === "OPEN" || t.status === "ASSIGNED") {
      ctx.fillStyle = color("--orange");
      ctx.fillRect(t.pickup[0] + 0.32, t.pickup[1] + 0.32, 0.36, 0.36);
    }
  }
  for (const [name, x, y, r] of snap.people) {
    ctx.fillStyle = ink;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 7);
    ctx.fill();
    write(ctx, name, x, y + 0.55, 0.5, ink);
  }

  if (layers.paths) {
    for (const r of snap.robots) {
      if (r.state === "OFFLINE" || r.parked) continue;
      ctx.strokeStyle = color(`--${roleOf(r)}`);
      ctx.globalAlpha = !selected || r.id === selected ? 0.85 : 0.2;
      ctx.lineWidth = (r.id === selected ? 4 : 2) * px;
      ctx.beginPath();
      ctx.moveTo(standing(r)[0], standing(r)[1]);
      for (const [x, y] of r.path) ctx.lineTo(x + 0.5, y + 0.5);
      ctx.stroke();
      if (r.goal) {
        ctx.strokeRect(r.goal[0] + 0.15, r.goal[1] + 0.15, 0.7, 0.7);
      }
      ctx.globalAlpha = 1;
    }
  }
  if (layers.risk) {
    const seen = new Set<string>();
    for (const r of snap.robots) {
      for (const [peer, x, y, t, risk] of r.conflicts) {
        const pair = [r.id, peer].sort().join();
        if (seen.has(pair) || risk < 0.2) continue;
        seen.add(pair);
        ctx.strokeStyle = color("--critical");
        ctx.lineWidth = 2 * px;
        ctx.globalAlpha = 0.35 + 0.65 * risk;
        ctx.beginPath();
        ctx.arc(x, y, 0.75, 0, 7);
        ctx.stroke();
        ctx.globalAlpha = 1;
        write(ctx, clock(t).replace(/^0:0?/, "") + " s", x, y + 1.1, 0.5, ink);
      }
    }
  }

  for (const r of snap.robots) {
    const [rx, ry, turn] = standing(r);
    if (layers.twin && r.truth) {
      ctx.strokeStyle = ink;
      ctx.lineWidth = px;
      ctx.beginPath();
      ctx.arc(r.x, r.y, layout.radius + 0.12, 0, 7);
      ctx.stroke();
    }
    ctx.save();
    ctx.translate(rx, ry);
    ctx.fillStyle = color(`--${roleOf(r)}`);
    ctx.strokeStyle = r.id === selected ? ink : surface;
    ctx.lineWidth = (r.id === selected ? 3 : 2) * px;
    ctx.beginPath();
    ctx.arc(0, 0, layout.radius, 0, 7);
    ctx.fill();
    ctx.stroke();
    ctx.rotate(turn);
    ctx.fillStyle = "#ffffff";
    ctx.beginPath(); // points where the robot is facing
    ctx.moveTo(0.26, 0);
    ctx.lineTo(-0.1, 0.17);
    ctx.lineTo(-0.1, -0.17);
    ctx.fill();
    ctx.restore();
    const mark = markOf(r);
    write(ctx, r.id.replace(/^R0?/, ""), rx, ry + 0.68, 0.55, ink, 700);
    if (mark) {
      ctx.fillStyle = color(mark.color.slice(4, -1));
      ctx.beginPath();
      ctx.arc(rx + 0.42, ry + 0.36, 0.26, 0, 7);
      ctx.fill();
      write(ctx, mark.symbol, rx + 0.42, ry + 0.36, 0.36,
        mark.color === "var(--critical)" ? "#ffffff" : "#0b0b0b", 800);
    }
  }
}
