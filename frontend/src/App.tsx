import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useCommands, useDecisions, useHistory, useLayout, useSnapshot } from "./api";
import type { Snapshot } from "./api";
import Analytics from "./components/Analytics";
import FleetPanel from "./components/FleetPanel";
import Icon from "./components/icons";
import type { IconName } from "./components/icons";
import Kpis from "./components/Kpis";
import Loading, { SceneBoundary, hasWebGL } from "./components/Loading";
import SidePanel from "./components/SidePanel";
import Toolbar from "./components/Toolbar";
import type { Mode } from "./components/Toolbar";
import TopBar from "./components/TopBar";
import WarehouseMap from "./components/WarehouseMap";
import { useTools } from "./tools";
import type { Layer, Tool } from "./tools";

const Scene3D = lazy(() => import("./scene/Scene3D"));
const NARROW = "(max-width: 899px)"; // below this the side panels are drawers over the scene

export default function App() {
  const { snap, connected } = useSnapshot();
  const layout = useLayout(connected);
  const run = snap?.setup?.id;
  const decisions = useDecisions(run);
  const history = useHistory(run);
  const { send, notice } = useCommands();
  const [chosen, setSelected] = useState<string | null>(null);
  // The robot may be gone after a new run.
  const selected = snap?.robots.some((r) => r.id === chosen) ? chosen : null;
  const tools = useTools(layout, snap, send);
  const [webgl] = useState(hasWebGL);
  const [broken, setBroken] = useState(false);
  const [mode, setModeState] = useState<Mode>(webgl ? "overview" : "map");
  const [sheet, setSheet] = useState(false);
  const panels = usePanels();

  // Stable callbacks, so that memoized parts are not drawn again with every snapshot.
  const latest = useRef({ tools, selected, mode });
  latest.current = { tools, selected, mode };
  const setTool = useCallback((t: Tool) => latest.current.tools.setTool(t), []);
  const toggle = useCallback((k: Layer) => latest.current.tools.toggle(k), []);
  const clear = useCallback(() => latest.current.tools.clear(), []);
  const setMode = useCallback((m: Mode) => { setBroken(false); setModeState(m); }, []);
  const pick = useCallback((id: string) => {
    if (id !== latest.current.selected) { setSelected(id); return; }
    setSelected(null);
    if (latest.current.mode === "follow") setModeState("overview");
  }, []);
  // A click beside the robots must not end the ride, or make it jump to another robot.
  const pickInScene = useCallback((id: string | null) => {
    if (id || latest.current.mode !== "follow") setSelected(id);
  }, []);
  const fallBack = useCallback(() => { setBroken(true); setModeState("map"); }, []);

  const first = snap?.robots[0]?.id;
  useEffect(() => {
    if (mode === "follow" && !selected && first) setSelected(first);
  }, [mode, selected, first]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setTool("select"); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [setTool]);

  if (!layout || !snap) {
    return <Loading text={connected ? "Waiting for the first data…"
      : "Connecting to the dashboard server…"} />;
  }
  return (
    <div className="fixed inset-0 overflow-hidden">
      {mode !== "map" && (
        <div className="absolute inset-0">
          <SceneBoundary onError={fallBack}>
            <Suspense fallback={<Loading text="Preparing the 3D view…" />}>
              <div className="scene-in w-full h-full">
                <Scene3D layout={layout} snap={snap} selected={selected} onSelect={pickInScene}
                  tools={tools} view={mode} left={panels.left} right={panels.right} />
              </div>
            </Suspense>
          </SceneBoundary>
        </div>
      )}
      {/* Lets the pointer through to the scene, except on the panels. */}
      <div className="absolute inset-0 p-2 flex flex-col gap-2 pointer-events-none">
        <TopBar snap={snap} connected={connected} methods={layout.methods} send={send} />
        <main className="relative flex-1 min-h-0 flex gap-2">
          <Side open={panels.left} side="left" icon="robot" label="Show fleet"
            show={panels.toggleLeft}>
            <FleetPanel snap={snap} selected={selected} onPick={pick} send={send}
              following={mode === "follow"} canFollow={webgl} follow={() => setMode("follow")}
              collapse={panels.toggleLeft} />
          </Side>
          <div className="flex-1 min-w-0 flex flex-col items-center gap-2">
            <Kpis snap={snap} open={sheet} toggle={() => setSheet(!sheet)} />
            {snap.rules.stop && <StopNotice snap={snap} />}
            {(!webgl || broken) && (
              <p role="status" className="panel px-3 py-1.5 pointer-events-auto">
                The 3D view is not available {webgl ? "at the moment" : "in this browser"}.
                This is the 2D map.
              </p>
            )}
            {mode === "map"
              ? <WarehouseMap layout={layout} snap={snap} selected={selected} onSelect={setSelected}
                  tools={tools} legend={!sheet} />
              : <div className="flex-1" />}
            {notice && (
              <div role="status" className="panel solid arrive px-4 py-2 flex gap-2">
                <span aria-hidden className={notice.ok ? "text-good" : "text-critical"}>
                  {notice.ok ? "✓" : "✕"}
                </span>
                {notice.text}
              </div>
            )}
            <Toolbar tool={tools.tool} layers={tools.layers} mode={mode} webgl={webgl}
              setTool={setTool} toggle={toggle} clear={clear}
              setMode={setMode} />
          </div>
          <Side open={panels.right} side="right" icon="log" label="Show log"
            show={panels.toggleRight}>
            <SidePanel snap={snap} decisions={decisions} selected={selected}
              collapse={panels.toggleRight} />
          </Side>
        </main>
        {sheet && <Analytics snap={snap} history={history} close={() => setSheet(false)} />}
      </div>
      {snap.rules.stop && <div aria-hidden className="absolute inset-0 pointer-events-none border-3
        border-critical" />}
    </div>
  );
}

function StopNotice({ snap }: { snap: Snapshot }) {
  const reached = snap.robots.filter((r) => snap.rules.obeyed_by.includes(r.id)).length;
  return (
    <p role="alert" className="panel solid pointer-events-auto border-critical! px-3 py-2 flex
      items-center gap-2">
      <span className="text-critical"><Icon name="stop" size={18} /></span>
      <span><b className="font-semibold">Emergency stop is active.</b>{" "}
        <span className="text-muted">{reached} of {snap.robots.length} robots confirmed the
          order.</span></span>
    </p>
  );
}

/** A side panel, or a narrow button that brings it back. */
function Side({ open, side, icon, label, show, children }: {
  open: boolean; side: "left" | "right"; icon: IconName; label: string; show: () => void;
  children: ReactNode;
}) {
  if (!open) {
    return <button className="btn panel h-10! w-10 px-0! pointer-events-auto" aria-label={label}
      title={label} onClick={show}><Icon name={icon} size={18} /></button>;
  }
  const width = side === "left" ? "w-[256px] 2xl:w-[290px]" : "w-[312px] 2xl:w-[360px]";
  const edge = side === "left" ? "max-[899px]:left-0" : "max-[899px]:right-0";
  return (
    <div className={`${width} ${edge} shrink-0 min-h-0 max-w-full max-[899px]:absolute
      max-[899px]:inset-y-0 max-[899px]:z-20 max-[899px]:rounded-xl max-[899px]:bg-surface`}>
      {children}
    </div>
  );
}

/** Which side panels are open. On a narrow window at most one, and none at the start. */
function usePanels() {
  const [open, setOpen] = useState(() => {
    const wide = !matchMedia(NARROW).matches;
    return { left: wide, right: wide };
  });
  useEffect(() => {
    const query = matchMedia(NARROW);
    const change = () => setOpen({ left: !query.matches, right: !query.matches });
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);
  const toggle = (side: "left" | "right") => setOpen((old) => {
    const next = { ...old, [side]: !old[side] };
    if (next.left && next.right && matchMedia(NARROW).matches) {
      next[side === "left" ? "right" : "left"] = false;
    }
    return next;
  });
  return { ...open, toggleLeft: () => toggle("left"), toggleRight: () => toggle("right") };
}
