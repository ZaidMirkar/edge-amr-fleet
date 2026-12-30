import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

/** A button that opens a small dialog under it. Escape or a click elsewhere closes it. */
export default function Popover({ label, title, button, children }: {
  /** Name of the button, and hint shown over it. */
  label: string; title?: string; button: ReactNode; children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    // Capture, because the 3D view stops some pointer events.
    document.addEventListener("pointerdown", outside, true);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", outside, true);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div ref={root} className="min-[900px]:relative">
      <button ref={trigger} className="btn" aria-label={label} aria-expanded={open} title={title}
        aria-haspopup="dialog" onClick={() => setOpen(!open)}>{button}</button>
      {open && (
        <div role="dialog" aria-label={label}
          className="panel solid arrive absolute right-0 top-full mt-2 p-4 w-80 max-w-full
            min-[900px]:max-w-none">
          {children(() => { setOpen(false); trigger.current?.focus(); })}
        </div>
      )}
    </div>
  );
}
