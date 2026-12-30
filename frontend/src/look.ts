import type { Robot } from "./api";

/** What a robot is doing decides its colour. States that need attention also get a symbol. */
export type Role = "blue" | "orange" | "aqua" | "idle";

export function roleOf(robot: Robot): Role {
  if (robot.load) return "orange";
  if (robot.phase === "charging" || robot.phase === "to charger") return "aqua";
  if (robot.phase === "to pickup" || robot.phase === "picking") return "blue";
  return "idle";
}

export const ROLE_LABELS: Record<Role, string> = {
  blue: "Going to a pickup", orange: "Carrying a load", aqua: "Charging", idle: "Idle or parking",
};

export interface Mark { symbol: string; color: string; label: string }

export function markOf(robot: Robot): Mark | null {
  switch (robot.state) {
    case "OFFLINE": return { symbol: "✕", color: "var(--critical)", label: "Offline" };
    case "EMERGENCY_STOP": return { symbol: "■", color: "var(--critical)", label: "Emergency stop" };
    case "COMMUNICATION_DEGRADED":
      return { symbol: "!", color: "var(--serious)", label: "No contact with other robots" };
    case "WAITING": return { symbol: "…", color: "var(--warning)", label: "Waiting" };
    default: return null;
  }
}

export const stateLabel = (state: string) =>
  (state.charAt(0) + state.slice(1).toLowerCase()).replaceAll("_", " ");

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
