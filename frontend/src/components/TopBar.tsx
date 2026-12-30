import { useState } from "react";
import type { Send, Snapshot } from "../api";
import { clock } from "../look";
import Icon from "./icons";
import type { IconName } from "./icons";
import Popover from "./Popover";

interface Props {
  snap: Snapshot; connected: boolean; methods: Record<string, string>; send: Send;
}

export default function TopBar({ snap, connected, methods, send }: Props) {
  const stop = snap.rules.stop;
  const live = connected && snap.online;
  const loss = Math.round(snap.loss * 100);
  return (
    <header className="panel blurred relative z-30 pointer-events-auto px-3 py-2 flex flex-wrap
      items-center gap-x-3 gap-y-2">
      <h1 className="text-[15px] font-semibold tracking-tight whitespace-nowrap">
        AMR Fleet Monitor
      </h1>
      <span className="chip bg-raised"
        title={snap.simulated
          ? "Robot bodies and sensors are simulated. No physical robot is connected."
          : "No simulator is connected, so true positions and collision counts are not available."}>
        {snap.simulated ? "Simulation" : "External robots"}
      </span>
      <span className="flex items-center gap-1.5 whitespace-nowrap" role="status">
        <span aria-hidden style={{ color: live ? "var(--good)" : "var(--critical)" }}>
          {live ? "●" : "✕"}
        </span>
        {!connected ? "Dashboard server lost" : snap.online ? "Live" : "Warehouse not answering"}
      </span>
      <span className="tabular-nums font-semibold text-[15px]" title="Simulated time">
        {clock(snap.time)}</span>
      <span className="text-muted truncate min-w-0 flex-1 basis-0 max-[899px]:hidden"
        title={snap.setup?.label}>{snap.setup?.label}</span>
      <div className="ml-auto flex flex-wrap items-center gap-2">
        <button className={`btn ${snap.paused ? "primary" : ""}`}
          onClick={() => send(snap.paused ? "start" : "pause")}>
          <Icon name={snap.paused ? "play" : "pause"} />{snap.paused ? "Start" : "Pause"}
        </button>
        <Popover label="New run…" button={<><Icon name="renew" />New run…</>}>
          {(close) => <NewRun snap={snap} methods={methods} send={send} close={close} />}
        </Popover>
        <button className="btn" onClick={() => send("add_robot")} title="Add one robot">
          <Wide icon="robot" />+ Robot</button>
        <button className="btn" onClick={() => send("add_tasks", { count: 5 })}
          title="Add five random jobs"><Wide icon="box" />+ 5 jobs</button>
        <Popover label="Network" title={`Radio between the robots. Packet loss: ${loss}%`}
          button={<><Wide icon="network" />Network
            <span className="text-muted tabular-nums hidden min-[1240px]:inline">
              {loss}% loss</span></>}>
          {() => <NetworkControls snap={snap} send={send} />}
        </Popover>
        <span aria-hidden className="w-px h-6 bg-edge mx-1" />
        <button onClick={() => send("estop", { on: !stop })}
          className={`btn ${stop ? "primary" : "danger"}`}>
          <Icon name={stop ? "play" : "stop"} />
          {stop ? "Release emergency stop" : "Emergency stop"}
        </button>
      </div>
    </header>
  );
}

/** An icon that gives way to the name of the method on a narrow bar. */
const Wide = ({ icon }: { icon: IconName }) =>
  <span className="hidden min-[1240px]:block"><Icon name={icon} /></span>;

function NetworkControls({ snap, send }: { snap: Snapshot; send: Send }) {
  const loss = Math.round(snap.loss * 100);
  const split = () => {
    const names = snap.robots.map((r) => r.id);
    const half = Math.ceil(names.length / 2);
    return send("network", { action: "partition", groups: [names.slice(0, half), names.slice(half)] });
  };
  return (
    <div className="flex flex-col gap-3">
      <p className="text-muted">Disturb the radio between the robots and watch how they cope.</p>
      <label className="flex items-center justify-between gap-2">
        Packet loss
        <select className="field w-24" value={String(loss)}
          onChange={(e) => send("network", {
            action: "set_loss", loss: Number(e.target.value) / 100, burst_length: 1,
          })}>
          {[...new Set([0, 1, 10, 30, 50, loss])].sort((a, b) => a - b)
            .map((v) => <option key={v} value={v}>{v}%</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-2">
        <button className="btn" onClick={split}
          title="Robots in one half can no longer hear the other half">Split network</button>
        <button className="btn" onClick={() => send("network", { action: "heal" })}>Heal</button>
      </div>
    </div>
  );
}

function NewRun({ snap, methods, send, close }:
  { snap: Snapshot; methods: Record<string, string>; send: Send; close: () => void }) {
  const [robots, setRobots] = useState(snap.setup?.robots ?? 3);
  const [tasks, setTasks] = useState(snap.setup?.tasks ?? 12);
  const [seed, setSeed] = useState(snap.setup?.seed ?? 1);
  const [method, setMethod] = useState(snap.setup?.method ?? "P");
  const [busy, setBusy] = useState(false);
  const start = async () => {
    setBusy(true);
    const ok = await send("reset", { robots, tasks, seed, method });
    setBusy(false);
    if (ok) close();
  };
  const number = (label: string, value: number, set: (v: number) => void, min: number, max: number) => (
    <label className="flex flex-col gap-1 min-w-0 text-muted">{label}
      <input className="field w-full" type="number" min={min} max={max} value={value}
        onChange={(e) => set(Number(e.target.value))} />
    </label>
  );
  return (
    <form className="flex flex-col gap-3"
      onSubmit={(e) => { e.preventDefault(); void start(); }}>
      <div className="grid grid-cols-3 gap-2">
        {number("Robots", robots, setRobots, 1, 20)}
        {number("Jobs", tasks, setTasks, 0, 300)}
        {number("Seed", seed, setSeed, 0, 99999)}
      </div>
      <label className="flex flex-col gap-1 text-muted">Method
        <select className="field w-full" value={method} onChange={(e) => setMethod(e.target.value)}>
          {Object.entries(methods).map(([k, name]) => <option key={k} value={k}>{name}</option>)}
        </select>
      </label>
      <p className="text-muted">
        This ends the current run. The same seed gives the same jobs, so methods can be compared.
      </p>
      <button className="btn primary" disabled={busy}>
        {busy ? "Starting…" : "Start new run"}</button>
    </form>
  );
}
