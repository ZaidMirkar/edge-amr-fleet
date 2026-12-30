import type { Snapshot } from "../api";
import Icon from "./icons";

export interface Tile {
  label: string; short?: string; value: string; hint?: string; alarm?: boolean;
}

/** All metrics of the present run. Contacts are only known when a simulator is connected. */
export function tilesOf(snap: Snapshot): Record<string, Tile> {
  const m = snap.metrics;
  const kbps = snap.time > 1 ? (8 * snap.network.bytes) / snap.time / 1000 : 0;
  const truth = (text: number | string) => (snap.simulated ? String(text) : "–");
  return {
    delivered: { label: "Jobs delivered", short: "Delivered",
      value: truth(`${m.completed} / ${m.announced}`) },
    time: { label: "Average job time", short: "Job time", hint: "From announcement to delivery",
      value: m.completed ? `${m.mean_s.toFixed(0)} s` : "–" },
    distance: { label: "Distance", value: truth(`${m.distance_m.toFixed(0)} m`) },
    energy: { label: "Energy", value: truth(`${m.energy_wh.toFixed(0)} Wh`) },
    utilization: { label: "Utilization", value: `${Math.round(100 * m.utilization)}%`,
      hint: "Share of robot time spent on jobs" },
    reroutes: { label: "Reroutes", value: String(m.reroutes) },
    collisions: { label: "Collisions", value: truth(m.collisions),
      hint: "Contacts in the simulator's ground truth", alarm: snap.simulated && m.collisions > 0 },
    near: { label: "Near misses", value: truth(m.near_misses),
      hint: "Closer than 20 cm while approaching" },
    deadlocks: { label: "Deadlocks resolved", short: "Deadlocks",
      value: m.deadlocks ? `${m.deadlocks} (${m.recovery_s.toFixed(0)} s)` : "0",
      hint: "In brackets: average time until moving again" },
    heard: { label: "Heard from robots", value: `${kbps.toFixed(0)} kbit/s` },
  };
}

const MAIN = ["delivered", "time", "utilization", "collisions", "near", "deadlocks"];

export default function Kpis({ snap, open, toggle }:
  { snap: Snapshot; open: boolean; toggle: () => void }) {
  const tiles = tilesOf(snap);
  return (
    <section aria-label="Key figures" className="panel blurred pointer-events-auto max-w-full flex
      items-center pl-1 pr-2 py-1.5">
      <dl className="flex overflow-x-auto">
        {MAIN.map((k) => (
          <div key={k} className="px-2 min-[1240px]:px-2.5 border-r border-edge whitespace-nowrap"
            title={[tiles[k]!.label, tiles[k]!.hint].filter(Boolean).join(". ")}>
            <dt className="text-muted text-[11px]">{tiles[k]!.short ?? tiles[k]!.label}</dt>
            <Value tile={tiles[k]!} />
          </div>
        ))}
      </dl>
      <button className="btn ml-2" aria-expanded={open} onClick={toggle} aria-label="Analytics"
        title="All figures, charts and table"><Icon name="chart" />
        <span className="hidden min-[1400px]:inline">Analytics</span></button>
    </section>
  );
}

export function Value({ tile }: { tile: Tile }) {
  return (
    <dd className="text-[16px] font-semibold tabular-nums flex items-center gap-1
      whitespace-nowrap">
      {tile.alarm && <span className="text-critical"><Icon name="risk" /></span>}{tile.value}
    </dd>
  );
}
