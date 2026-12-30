import { memo } from "react";
import { HINTS, LAYERS, TOOLS } from "../tools";
import type { Layer, Layers, Tool } from "../tools";
import Icon from "./icons";
import type { IconName } from "./icons";

export type Mode = "overview" | "follow" | "top" | "map";
const MODES: Record<Mode, string> = {
  overview: "Overview", follow: "Follow", top: "Top", map: "2D map",
};
const TOOL_ICONS: Record<Tool, IconName> = {
  select: "select", block: "block", zone: "zone", job: "job", person: "person", dead: "silent",
};
const LAYER_ICONS: Record<Layer, IconName> = {
  heat: "heat", risk: "risk", paths: "path", twin: "twin",
};

interface Props {
  tool: Tool; layers: Layers; mode: Mode; webgl: boolean;
  setTool: (t: Tool) => void; toggle: (l: Layer) => void; clear: () => void;
  setMode: (m: Mode) => void;
}

/** Dock with camera, map tools and layers. The callbacks must be stable, or memo is useless. */
export default memo(function Toolbar(p: Props) {
  // Labels need about 820 px; the container query measures the space between the side panels.
  const label = "hidden @min-[820px]:block text-[11px] leading-none whitespace-nowrap";
  const button = "tool @min-[820px]:h-12";
  return (
    <div className="@container w-full flex justify-center">
      <div className="panel blurred pointer-events-auto p-1.5 max-w-full">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-1 pb-1.5">
          <p className="flex-1 min-w-44 max-w-[440px]" aria-live="polite">
            <b className="font-semibold">{TOOLS[p.tool]}.</b>{" "}
            <span className="text-muted">{HINTS[p.tool]}</span>
          </p>
          <div role="group" aria-label="Camera" className="flex rounded-lg bg-raised p-0.5">
            {(Object.keys(MODES) as Mode[]).map((m) => (
              <button key={m} aria-pressed={p.mode === m} onClick={() => p.setMode(m)}
                disabled={!p.webgl && m !== "map"}
                className="tool flex-row! h-7! px-2! gap-1.5! disabled:opacity-40">
                <span className="hidden @min-[700px]:block"><Icon name={m} size={14} /></span>
                {MODES[m]}</button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-0.5 border-t border-edge
          pt-1.5">
          {(Object.keys(TOOLS) as Tool[]).map((t) => (
            <button key={t} aria-pressed={p.tool === t} aria-label={TOOLS[t]} className={button}
              title={`${TOOLS[t]}: ${HINTS[t]}`} onClick={() => p.setTool(t)}>
              <Icon name={TOOL_ICONS[t]} size={18} /><span className={label}>{TOOLS[t]}</span>
            </button>
          ))}
          <button className={button} onClick={p.clear} aria-label="Clear all"
            title="Clear all: remove obstacles, people, restricted zones and dead zones">
            <Icon name="clear" size={18} /><span className={label}>Clear all</span>
          </button>
          <span aria-hidden className="w-px h-6 bg-edge mx-1" />
          {(Object.keys(LAYERS) as Layer[]).map((k) => (
            <label key={k} className={button} title={`Show layer: ${LAYERS[k]}`}>
              <input type="checkbox" className="sr-only" aria-label={LAYERS[k]}
                checked={p.layers[k]} onChange={() => p.toggle(k)} />
              <Icon name={LAYER_ICONS[k]} size={18} /><span className={label}>{LAYERS[k]}</span>
            </label>
          ))}
        </div>
      </div>
    </div>
  );
});
