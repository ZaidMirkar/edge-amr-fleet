import { memo } from "react";
import type { Robot, Send, Snapshot } from "../api";
import { ROLE_LABELS, markOf, roleOf, stateLabel } from "../look";
import type { Role } from "../look";
import Icon from "./icons";

interface Props {
  snap: Snapshot; selected: string | null; following: boolean; canFollow: boolean; send: Send;
  /** Selects a robot, or nobody if it is already selected. Must be stable. */
  onPick: (id: string) => void; follow: () => void; collapse: () => void;
}

export default function FleetPanel(p: Props) {
  const { snap, selected, send } = p;
  const robot = snap.robots.find((r) => r.id === selected);
  return (
    <section aria-label="Fleet" className="panel pointer-events-auto flex flex-col h-full min-h-0">
      <div className="flex items-center p-2 pl-3 border-b border-edge">
        <h2 className="title flex-1">Fleet ({snap.robots.length})</h2>
        <button className="btn quiet" aria-label="Hide fleet" title="Hide this panel"
          onClick={p.collapse}><Icon name="left" /></button>
      </div>
      <ul className="overflow-y-auto flex-1 p-1.5 min-h-24 flex flex-col gap-1">
        {snap.robots.map((r) => {
          const mark = markOf(r);
          return (
            <li key={r.id}>
              <Card id={r.id} active={r.id === selected} role={roleOf(r)}
                state={stateLabel(r.state)}
                symbol={mark?.symbol} color={mark?.color} job={r.task ?? "no job"}
                percent={Math.round(r.battery * 100)} onPick={p.onPick} />
            </li>
          );
        })}
      </ul>
      {robot
        ? <Details robot={robot} radioOff={snap.radio_off.includes(robot.id)} send={send}
            following={p.following} canFollow={p.canFollow} follow={p.follow} onPick={p.onPick} />
        : <Key />}
    </section>
  );
}

interface CardProps {
  id: string; active: boolean; role: Role; state: string; symbol?: string; color?: string;
  job: string; percent: number; onPick: (id: string) => void;
}

/** Gets plain values, so that a card is only drawn again when something on it changed. */
const Card = memo(function Card(p: CardProps) {
  return (
    <button onClick={() => p.onPick(p.id)} aria-pressed={p.active}
      className={`w-full text-left rounded-lg px-2.5 py-1.5 cursor-pointer border hover:bg-raised ${
        p.active ? "bg-raised border-blue" : "border-transparent"}`}>
      <span className="flex items-center gap-2">
        <span aria-hidden className="size-2.5 rounded-full" title={ROLE_LABELS[p.role]}
          style={{ background: `var(--${p.role})` }} />
        <span className="font-semibold">{p.id}</span>
        <span className="flex-1 truncate">
          {p.symbol && <span aria-hidden className="font-bold mr-1" style={{ color: p.color }}>
            {p.symbol}</span>}
          {p.state}
        </span>
        <span className="text-muted">{p.job}</span>
      </span>
      <Battery percent={p.percent} />
    </button>
  );
});

function Battery({ percent }: { percent: number }) {
  const low = percent < 25;
  const color = percent < 10 ? "var(--critical)" : low ? "var(--warning)" : "var(--idle)";
  return (
    <span className="flex items-center gap-2 ml-[18px]">
      <span className="h-1 flex-1 rounded-full bg-raised overflow-hidden"
        role="meter" aria-label="Battery" aria-valuenow={percent} aria-valuemin={0}
        aria-valuemax={100}>
        <span className="block h-full rounded-full"
          style={{ width: `${percent}%`, background: color }} />
      </span>
      <span className="tabular-nums text-[12px] text-right text-muted">
        {low && <span style={{ color }}>▼ low </span>}{percent}%</span>
    </span>
  );
}

/** Meaning of the colours, in the place where the details appear later. */
function Key() {
  return (
    <div className="border-t border-edge px-3 py-2.5 text-muted">
      <p className="mb-1.5">Select a robot for details.</p>
      <ul className="grid gap-0.5 text-[12px]">
        {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
          <li key={r} className="flex items-center gap-2">
            <span aria-hidden className="size-2 rounded-full"
              style={{ background: `var(--${r})` }} />
            {ROLE_LABELS[r]}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Details({ robot, radioOff, send, following, canFollow, follow, onPick }: {
  robot: Robot; radioOff: boolean; send: Send; following: boolean; canFollow: boolean;
  follow: () => void; onPick: (id: string) => void;
}) {
  const rows: [string, string][] = [
    ["Doing", robot.phase || "–"],
    ["Job", [robot.task, robot.next && `then ${robot.next}`].filter(Boolean).join(", ") || "–"],
    ["Speed", `${robot.v.toFixed(2)} m/s`],
    ["Heading", `${Math.round(((robot.theta * 180) / Math.PI + 360) % 360)}°`],
    ["Goes to", robot.goal ? `(${robot.goal.join(", ")})` : "–"],
    ["Waits for", robot.waiting_on.join(", ") || "nobody"],
    ["Collision risk", `${(100 * robot.risk).toFixed(0)}%`],
    ["Cannot hear", robot.lost_peers.join(", ") || "–"],
    ["Position error", robot.twin_error === undefined ? "–" : `${(100 * robot.twin_error).toFixed(1)} cm`],
    ["Computer", robot.cpu === null ? "–"
      : `${robot.cpu.toFixed(0)}% CPU, ${robot.memory_mb?.toFixed(0)} MB, max ${robot.step_ms?.toFixed(0)} ms`],
  ];
  return (
    <div className="border-t border-edge px-3 py-2.5 overflow-y-auto min-h-0 max-h-[65%]">
      <div className="flex items-center gap-1.5 mb-1.5">
        <h3 className="text-[15px] font-semibold flex-1">{robot.id}</h3>
        <button className="btn h-7!" aria-pressed={following} disabled={!canFollow}
          style={following ? { borderColor: "var(--blue)" } : undefined}
          title="Move the camera along with this robot" onClick={follow}>
          <Icon name="follow" size={14} />{following ? "Following" : "Follow"}</button>
        <button className="btn quiet" aria-label={`Deselect ${robot.id}`} title="Deselect"
          onClick={() => onPick(robot.id)}><Icon name="close" size={14} /></button>
      </div>
      <dl className="grid grid-cols-[92px_1fr] gap-y-0.5">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd className={k === "Computer" ? "" : "truncate"} title={v}>{v}</dd>
          </div>
        ))}
      </dl>
      <div className="grid grid-cols-2 gap-2 mt-2.5">
        <button className="btn" onClick={() =>
          send(robot.failed ? "recover_robot" : "fail_robot", { robot: robot.id })}>
          {robot.failed ? "Repair" : "Break down"}
        </button>
        <button className="btn" disabled={robot.failed} onClick={() =>
          send("network", { action: radioOff ? "radio_on" : "radio_off", robot_id: robot.id })}>
          {radioOff ? "Radio on" : "Radio off"}
        </button>
      </div>
    </div>
  );
}
