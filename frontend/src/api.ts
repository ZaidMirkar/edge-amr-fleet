import { useCallback, useEffect, useRef, useState } from "react";

export type XY = [number, number];

export interface Layout {
  width: number; height: number; cell: number; radius: number; max_payload: number;
  racks: XY[];
  stations: { id: string; kind: "PARKING" | "CHARGER" | "DROP" | "LOADING"; x: number; y: number }[];
  zones: { id: string; kind: string; cells: XY[] }[];
  methods: Record<string, string>;
}

export interface Robot {
  id: string; x: number; y: number; theta: number; v: number; state: string;
  link: "ALIVE" | "SUSPECT" | "LOST" | "UNKNOWN"; battery: number; risk: number; parked: boolean;
  waiting_on: string[]; holds: string[]; urgency: number; path: [number, number, number][];
  phase: string; task: string | null; next: string | null; charger: string | null;
  goal: XY | null; load: string | null;
  /** peer, x, y, seconds from now, risk */
  conflicts: [string, number, number, number, number][];
  lost_peers: string[]; cpu: number | null; memory_mb: number | null; step_ms: number | null;
  twin_error?: number; truth?: [number, number, number]; failed?: boolean;
}

export interface Task {
  id: string; pickup: XY; drop: XY; mass: number; owner: string; age: number;
  status: "OPEN" | "ASSIGNED" | "CARRIED" | "STRANDED" | "DONE";
}

export interface Metrics {
  completed: number; announced: number; mean_s: number; distance_m: number; energy_wh: number;
  reroutes: number; deadlocks: number; retreats: number; recovery_s: number; collisions: number;
  near_misses: number; utilization: number; throughput: number;
}

export interface Snapshot {
  time: number; online: boolean; paused: boolean; simulated: boolean;
  setup: { id: number; robots: number; tasks: number; method: string; label: string; seed: number }
    | null;
  robots: Robot[]; tasks: Task[]; hazards: XY[]; blocked: XY[];
  people: [string, number, number, number][];
  loss: number; dead_zones: Record<string, [number, number, number, number]>; radio_off: string[];
  heat: [number, number, number][]; crowding: Record<string, number>; metrics: Metrics;
  rules: { stop: boolean; zones: Record<string, XY[]>; obeyed_by: string[] };
  network: { packets: number; bytes: number; stale: number; malformed: number };
}

export interface Decision {
  id: number; time: number; robot: string; rule: string; text: string;
  level: "info" | "warning" | "serious" | "critical";
}

export interface HistoryPoint {
  time: number; completed: number; distance_m: number; energy_wh: number; reroutes: number;
  utilization: number; near_misses: number;
}

async function get<T>(path: string): Promise<T> {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json() as Promise<T>;
}

/** Live snapshots. Reconnects by itself, for example after the gateway was restarted. */
export function useSnapshot(): { snap: Snapshot | null; connected: boolean } {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    let socket: WebSocket | null = null;
    let timer = 0;
    let closed = false;
    const open = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${location.host}/ws`);
      socket.onopen = () => setConnected(true);
      socket.onmessage = (event) => setSnap(JSON.parse(event.data as string) as Snapshot);
      socket.onclose = () => {
        setConnected(false);
        if (!closed) timer = window.setTimeout(open, 1000);
      };
    };
    open();
    return () => { closed = true; clearTimeout(timer); socket?.close(); };
  }, []);
  return { snap, connected };
}

export function useLayout(connected: boolean): Layout | null {
  const [layout, setLayout] = useState<Layout | null>(null);
  useEffect(() => {
    if (!connected) return;
    let active = true;
    const load = async () => {
      while (active) {
        try {
          const fresh = await get<Layout>("/api/layout");
          // The same object if nothing changed, or the 3D hall would be built again.
          setLayout((old) => (JSON.stringify(old) === JSON.stringify(fresh) ? old : fresh));
          return;
        } catch { await new Promise((done) => setTimeout(done, 1000)); }
      }
    };
    void load();
    return () => { active = false; };
  }, [connected]);
  return layout;
}

/** Repeats a request while the page is open. Restarts when ``run`` changes. */
function usePolling(task: () => Promise<void>, every: number, run: unknown) {
  const latest = useRef(task);
  latest.current = task;
  useEffect(() => {
    let active = true;
    const loop = async () => {
      while (active) {
        await latest.current().catch(() => undefined); // the connection badge reports outages
        await new Promise((done) => setTimeout(done, every));
      }
    };
    void loop();
    return () => { active = false; };
  }, [every, run]);
}

export function useDecisions(run: number | undefined): Decision[] {
  const [items, setItems] = useState<Decision[]>([]);
  const last = useRef(0);
  useEffect(() => { last.current = 0; setItems([]); }, [run]);
  usePolling(async () => {
    const fresh = await get<Decision[]>(`/api/log?after=${last.current}`);
    if (!fresh.length) return;
    last.current = fresh[fresh.length - 1]!.id;
    // Two requests may overlap, so skip entries we already have.
    setItems((old) => {
      const newest = old.at(-1)?.id ?? 0;
      return [...old, ...fresh.filter((d) => d.id > newest)].slice(-400);
    });
  }, 700, run);
  return items;
}

export function useHistory(run: number | undefined): HistoryPoint[] {
  const [points, setPoints] = useState<HistoryPoint[]>([]);
  usePolling(async () => setPoints(await get<HistoryPoint[]>("/api/history")), 2000, run);
  return points;
}

export type Send = (command: string, args?: Record<string, unknown>) => Promise<boolean>;

/** Sends operator requests and keeps the latest answer for display. */
export function useCommands(): { send: Send; notice: { text: string; ok: boolean } | null } {
  const [notice, setNotice] = useState<{ text: string; ok: boolean } | null>(null);
  const timer = useRef(0);
  const send = useCallback<Send>(async (command, args = {}) => {
    let ok = false;
    let text = "The dashboard server does not answer";
    try {
      const answer = await fetch(`/api/command/${command}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(args),
      });
      const body = (await answer.json()) as { message?: string; detail?: string };
      ok = answer.ok;
      text = body.message ?? body.detail ?? "Refused";
    } catch { /* keep the message above */ }
    setNotice({ text, ok });
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setNotice(null), 5000);
    return ok;
  }, []);
  return { send, notice };
}

/** Where a robot really stands: x, y, theta. Only the simulator knows this. A real robot is shown
 * where it believes to be. */
export const standing = (r: Robot): [number, number, number] => r.truth ?? [r.x, r.y, r.theta];
