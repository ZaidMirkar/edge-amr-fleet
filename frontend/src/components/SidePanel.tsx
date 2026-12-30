import { memo, useMemo, useState } from "react";
import type { Decision, Snapshot, Task } from "../api";
import { clock } from "../look";
import Icon from "./icons";
import type { IconName } from "./icons";

const LEVELS = {
  warning: { symbol: "▲", color: "var(--warning)", label: "Warning" },
  serious: { symbol: "◆", color: "var(--serious)", label: "Serious" },
  critical: { symbol: "■", color: "var(--critical)", label: "Critical" },
} as const;
const TABS = ["Decisions", "Alerts", "Jobs"] as const;
const LISTED = 80; // the server sends at most this many jobs

export default function SidePanel({ snap, decisions, selected, collapse }: {
  snap: Snapshot; decisions: Decision[]; selected: string | null; collapse: () => void;
}) {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Decisions");
  const mine = useMemo(
    () => decisions.filter((d) => !selected || d.robot === selected), [decisions, selected]);
  const alerts = useMemo(() => mine.filter((d) => d.level !== "info"), [mine]);
  const open = snap.tasks.filter((t) => t.status !== "DONE").length;
  const count = {
    Decisions: mine.length, Alerts: alerts.length, Jobs: open >= LISTED ? `${LISTED}+` : open,
  };
  return (
    <section aria-label="Decisions, alerts and jobs"
      className="panel pointer-events-auto flex flex-col h-full min-h-0">
      <div className="flex items-center gap-1 p-2 border-b border-edge">
        <div role="tablist" className="flex flex-1 gap-1">
          {TABS.map((name) => (
            <button key={name} role="tab" aria-selected={tab === name} onClick={() => setTab(name)}
              className={`h-7 px-2 rounded-md cursor-pointer whitespace-nowrap ${
                tab === name ? "bg-raised font-semibold" : "text-muted hover:text-ink"}`}>
              {name} <span className="text-muted font-normal tabular-nums">{count[name]}</span>
            </button>
          ))}
        </div>
        <button className="btn quiet" aria-label="Hide log" title="Hide this panel"
          onClick={collapse}><Icon name="right" /></button>
      </div>
      {selected && tab !== "Jobs" && (
        <p className="px-3 pt-2 text-muted">Only {selected}. Deselect it to see everyone.</p>
      )}
      <div role="tabpanel" aria-label={tab} tabIndex={0}
        className="overflow-y-auto flex-1 px-3 py-1">
        {tab === "Jobs" ? <Jobs tasks={snap.tasks} />
          : <Entries items={tab === "Alerts" ? alerts : mine} />}
      </div>
    </section>
  );
}

/** What a rule is about. The names are those in backend/agents/decision_log.py. */
function kindOf(rule: string): [IconName, string] {
  if (rule === "peer_lost" || rule === "isolated") return ["silent", "Contact lost"];
  if (rule === "peer_found" || rule === "reconnected") return ["network", "Contact"];
  if (rule === "no_route") return ["block", "No route"];
  if (rule.startsWith("reroute") || rule === "drop_diverted") return ["path", "Route"];
  if (rule === "priority_lost") return ["wait", "Right of way"];
  if (rule === "deadlock") return ["deadlock", "Deadlock"];
  if (rule === "retreat") return ["retreat", "Made room"];
  if (rule.startsWith("charge")) return ["bolt", "Battery"];
  if (rule === "stopped") return ["stop", "Emergency stop"];
  if (rule === "released") return ["play", "Released"];
  if (rule === "zones") return ["zone", "Restricted zones"];
  if (rule === "shield_stop") return ["shield", "Safety stop"];
  if (rule.startsWith("task") || rule === "resumed" || rule === "load_missing") {
    return ["box", "Job"];
  }
  return ["log", "Decision"];
}

interface Group { first: Decision; last: Decision; count: number }

/** Joins repeats that directly follow each other, for example a robot standing before a person. */
function join(items: Decision[]): Group[] {
  const groups: Group[] = [];
  for (const d of items) {
    const group = groups.at(-1);
    if (group && group.last.text === d.text) { group.last = d; group.count++; }
    else groups.push({ first: d, last: d, count: 1 });
  }
  return groups;
}

const Entries = memo(function Entries({ items }: { items: Decision[] }) {
  const groups = useMemo(() => join(items), [items]);
  if (!items.length) return <p className="text-muted py-2">Nothing yet.</p>;
  return (
    <ul>
      {groups.slice(-120).reverse().map((g) => (
        <Entry key={g.first.id} item={g.last} count={g.count} since={g.first.time} />
      ))}
    </ul>
  );
});

const Entry = memo(function Entry({ item, count, since }:
  { item: Decision; count: number; since: number }) {
  const level = item.level === "info" ? null : LEVELS[item.level];
  const [icon, kind] = kindOf(item.rule);
  // The reason is set apart from the action. The words themselves stay as the robot sent them.
  const split = item.text.indexOf(" because ");
  const action = split < 0 ? item.text : item.text.slice(0, split);
  return (
    <li className="arrive grid grid-cols-[28px_1fr] gap-2.5 py-2.5 border-b border-edge
      last:border-0">
      <span aria-hidden className="size-7 rounded-lg bg-raised grid place-items-center"
        style={{ color: level?.color ?? "#a9c9ee" }}><Icon name={icon} /></span>
      <div className="min-w-0">
        <p className="flex items-baseline gap-2 text-[12px] text-muted">
          <b className="font-semibold text-ink">{item.robot}</b>{kind}
          {level && <span style={{ color: level.color }}>{level.symbol} {level.label}</span>}
          <span className="ml-auto tabular-nums">{clock(item.time)}</span>
        </p>
        <p className="mt-0.5">{action}
          {split >= 0 && <span className="text-muted">{item.text.slice(split)}</span>}</p>
        {count > 1 && <p className="text-[12px] text-muted tabular-nums">
          {count} times since {clock(since)}</p>}
      </div>
    </li>
  );
});

const STATUS: Record<Task["status"], string> = {
  OPEN: "On offer", ASSIGNED: "Assigned", CARRIED: "On the way", STRANDED: "◆ Stranded",
  DONE: "✓ Delivered",
};

function Jobs({ tasks }: { tasks: Task[] }) {
  if (!tasks.length) return <p className="text-muted py-2">No jobs yet. Add some at the top.</p>;
  return (
    <table className="w-full">
      <thead className="text-muted text-left">
        <tr>{["Job", "Status", "Robot"].map((h) =>
          <th key={h} className="font-normal py-1.5">{h}</th>)}
          <th className="font-normal text-right">Load</th></tr>
      </thead>
      <tbody>{tasks.map((t) => (
        <JobRow key={t.id} id={t.id} status={t.status} owner={t.owner} mass={t.mass}
          way={`(${t.pickup.join(", ")}) to (${t.drop.join(", ")})`} />))}</tbody>
    </table>
  );
}

const JobRow = memo(function JobRow({ id, status, owner, mass, way }:
  Pick<Task, "id" | "status" | "owner" | "mass"> & { way: string }) {
  return (
    <tr className={`border-t border-edge ${status === "DONE" ? "text-muted" : ""}`}>
      <td className="py-1.5 font-semibold" title={way}>{id}</td>
      <td className={status === "STRANDED" ? "text-serious" : ""}>{STATUS[status]}</td>
      <td>{owner || "–"}</td>
      <td className="text-right tabular-nums">{mass.toFixed(0)} kg</td>
    </tr>
  );
});
