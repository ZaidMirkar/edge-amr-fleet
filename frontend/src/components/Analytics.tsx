import { memo, useState } from "react";
import {
  CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { HistoryPoint, Snapshot } from "../api";
import { clock } from "../look";
import Icon from "./icons";
import { Value, tilesOf } from "./Kpis";

const CHARTS: { key: keyof HistoryPoint; title: string; format: (v: number) => string }[] = [
  { key: "completed", title: "Jobs delivered", format: (v) => v.toFixed(0) },
  { key: "utilization", title: "Share of robot time spent on jobs", format: (v) => `${Math.round(100 * v)}%` },
  { key: "energy_wh", title: "Energy used (Wh)", format: (v) => v.toFixed(0) },
  { key: "reroutes", title: "Reroutes", format: (v) => v.toFixed(0) },
];

/** Sheet at the bottom with every figure, the charts and the table. */
export default function Analytics({ snap, history, close }:
  { snap: Snapshot; history: HistoryPoint[]; close: () => void }) {
  const [table, setTable] = useState(false);
  return (
    <section className="panel solid arrive pointer-events-auto p-3 max-h-[42vh]
      overflow-y-auto shrink-0"
      aria-label="Analytics">
      <div className="flex items-start gap-3">
        <dl className="flex-1 grid gap-x-3 gap-y-2 grid-cols-2 sm:grid-cols-5 xl:grid-cols-10">
          {Object.values(tilesOf(snap)).map((tile) => (
            <div key={tile.label} title={tile.hint}>
              <dt className="text-muted text-[12px]">{tile.label}</dt>
              <Value tile={tile} />
            </div>
          ))}
        </dl>
        <button className="btn" aria-pressed={table} onClick={() => setTable(!table)}>
          {table ? "Show charts" : "Show as table"}
        </button>
        <button className="btn quiet" aria-label="Close analytics" onClick={close}>
          <Icon name="close" /></button>
      </div>
      {table ? <HistoryTable points={history} /> : <Charts history={history} />}
    </section>
  );
}

/** The history changes every two seconds, the snapshot ten times a second. */
const Charts = memo(function Charts({ history }: { history: HistoryPoint[] }) {
  return (
    <div className="grid gap-4 grid-cols-1 md:grid-cols-2 xl:grid-cols-4 mt-3">
      {CHARTS.map((c) => (
        <figure key={c.key} className="m-0">
          <figcaption className="text-muted mb-1">{c.title}</figcaption>
          <ResponsiveContainer width="100%" height={130}>
            <LineChart data={history} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--grid)" vertical={false} />
              <XAxis dataKey="time" type="number" domain={[0, "dataMax"]} tickFormatter={clock}
                stroke="var(--axis)" tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false} minTickGap={40} />
              <YAxis tickCount={3} tickFormatter={c.format} stroke="none"
                allowDecimals={c.key === "utilization"}
                domain={c.key === "utilization" ? [0, 1] : [0, "auto"]}
                tick={{ fill: "var(--muted)", fontSize: 11 }} width={48} />
              <Tooltip labelFormatter={(t) => clock(Number(t))}
                formatter={(v) => [c.format(Number(v)), c.title]}
                contentStyle={{ background: "var(--surface)", border: "1px solid var(--edge)",
                  borderRadius: 6 }} itemStyle={{ color: "var(--ink)" }} />
              <Line dataKey={c.key} stroke="var(--blue)" strokeWidth={2} dot={false}
                isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </figure>
      ))}
    </div>
  );
});

const HistoryTable = memo(function HistoryTable({ points }: { points: HistoryPoint[] }) {
  return (
    <div className="max-h-48 overflow-y-auto mt-1">
      <table className="w-full text-right tabular-nums">
        <thead className="text-muted sticky top-0 bg-surface">
          <tr><th className="font-normal text-left">Time</th>
            {CHARTS.map((c) => <th key={c.key} className="font-normal">{c.title}</th>)}</tr>
        </thead>
        <tbody>
          {[...points].reverse().filter((_, i) => i % 5 === 0).map((p) => (
            <tr key={p.time}><td className="text-left">{clock(p.time)}</td>
              {CHARTS.map((c) => <td key={c.key}>{c.format(p[c.key])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
});
