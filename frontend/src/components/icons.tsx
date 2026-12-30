/** Line icons on a 24 x 24 grid, drawn here because the dashboard must work without a network. */
const PATHS = {
  play: "M8 5l11 7-11 7z",
  pause: "M8 5v14M16 5v14",
  renew: "M20 11a8 8 0 1 0-2 6M20 5v6h-6",
  robot: "M4 13h16v5H4zM7 18v2M17 18v2M8 13V9h8v4M12 9V5",
  box: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8",
  network: "M12 20h.01M8.5 16.5a5 5 0 0 1 7 0M5.5 13a9.5 9.5 0 0 1 13 0M2.5 9.5a14 14 0 0 1 19 0",
  silent: "M12 20h.01M8.5 16.5a5 5 0 0 1 7 0M5.5 13a9.5 9.5 0 0 1 4-2.300M2.5 9.5a14 14 0 0 1 4-2.600M11 6a14 14 0 0 1 10.5 3.5M4 4l16 16",
  stop: "M8 3h8l5 5v8l-5 5H8l-5-5V8zM9 9h6v6H9z",
  select: "M5 3l14 8-6 2-3 6z",
  block: "M3 8h18v7H3zM6 15v5M18 15v5M7 15l5-7M13 15l5-7",
  zone: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM7 12h10",
  job: "M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11zM12 7.5v5M9.5 10h5",
  person: "M12 4a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM6.5 20v-3a5.5 5.5 0 0 1 11 0v3",
  clear: "M9 20l-5-5 10-10 6 6-9 9zM9 10l6 6M9 20h11",
  heat: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6zM16 17h2",
  risk: "M12 4l9 16H3zM12 10v4M12 17h.01",
  path: "M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 17h6a3.5 3.5 0 0 0 0-7h-4a3 3 0 0 1 0-6h1",
  twin: "M9 6a6 6 0 1 0 0 12A6 6 0 0 0 9 6zM15 6a6 6 0 0 1 0 12",
  overview: "M3 14l9 5 9-5-9-5zM3 14V9l9-5 9 5v5",
  follow: "M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM12 2v5M12 17v5M2 12h5M17 12h5",
  top: "M4 4h16v16H4zM9 4v16M15 4v16",
  map: "M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  chart: "M4 4v16h16M8 15l4-5 3 3 5-7",
  close: "M6 6l12 12M18 6L6 18",
  log: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  wait: "M7 3h10M7 21h10M8 3c0 5 8 6 8 9s-8 4-8 9M16 3c0 5-8 6-8 9s8 4 8 9",
  deadlock: "M3 12h7M7 9l3 3-3 3M21 12h-7M17 9l-3 3 3 3M12 5v14",
  retreat: "M9 6L4 11l5 5M4 11h10a5 5 0 0 1 5 5v3",
  bolt: "M13 3L5 14h6l-1 7 8-11h-6z",
  shield: "M12 3l8 3v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V6z",
  timer: "M12 6a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM12 10v4l2.5 1.5M10 3h4",
  gauge: "M4 18a9 9 0 1 1 16 0M12 14l4-5",
  check: "M5 13l4 4L19 7",
} as const;
export type IconName = keyof typeof PATHS;

export default function Icon({ name, size = 16 }: { name: IconName; size?: number }) {
  return (
    <svg aria-hidden width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className="shrink-0">
      <path d={PATHS[name]} />
    </svg>
  );
}
