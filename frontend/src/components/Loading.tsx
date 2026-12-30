import { Component } from "react";
import type { ReactNode } from "react";

/** Shown until the 3D view, or the first data, is there. */
export default function Loading({ text }: { text: string }) {
  return (
    <div role="status" className="absolute inset-0 grid place-items-center"
      style={{ background: "radial-gradient(ellipse at 50% 45%, #1a2738, var(--page) 70%)" }}>
      <div className="flex flex-col items-center gap-4 text-muted">
        <svg aria-hidden width="132" height="84" viewBox="0 0 132 84" fill="none" strokeWidth="1.5"
          strokeLinejoin="round">
          <path d="M6 50l60-34 60 34-60 30z" stroke="var(--axis)" />
          {[0, 1, 2].map((i) => (
            <path key={i} stroke="var(--blue)" opacity={0.9 - 0.2 * i}
              transform={`translate(${i * 20} ${i * 10})`}
              d="M24 40l28-16 10 5-28 16zM24 40V28l28-16 10 5v12M34 45V33l28-16M24 28l10 5" />
          ))}
        </svg>
        <span className="w-32 h-0.5 rounded-full overflow-hidden bg-raised">
          <span className="sweep block h-full w-1/3 rounded-full bg-blue" />
        </span>
        {text}
      </div>
    </div>
  );
}

/** Reports when the 3D view throws, so that the page can go on with the 2D map. */
export class SceneBoundary extends Component<
  { onError: () => void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  override componentDidCatch(error: unknown) {
    console.error("3D view:", error);
    this.props.onError();
  }
  override render() { return this.state.failed ? null : this.props.children; }
}

/** The 3D view needs WebGL 2. */
export function hasWebGL(): boolean {
  try {
    const context = document.createElement("canvas").getContext("webgl2");
    context?.getExtension("WEBGL_lose_context")?.loseContext(); // browsers allow only a few
    return context !== null;
  } catch { return false; }
}
