/**
 * Operations Universe layout. Pure: positions come only from the missions themselves, so the
 * picture is stable between visits (no force simulation, no randomness).
 */
import type { Mission, MissionStep } from "../../../lib/types";

export type Vec3 = [number, number, number];
export const MAX_MISSIONS = 24;

export const MISSION_COLOR: Record<string, string> = {
  planning: "#7c9cff", running: "#ffc857", awaiting_approval: "#e25cff", paused: "#94a3b8",
  completed: "#34d399", partial: "#facc15", blocked: "#ff6b6b", failed: "#ff6b6b", cancelled: "#64748b",
};
export const STEP_COLOR: Record<string, string> = {
  done: "#4cc9ff", running: "#ffc857", waiting: "#e25cff", pending: "#475569", failed: "#ff6b6b", blocked: "#ff6b6b", skipped: "#334155",
};
const ACTIVE = new Set(["planning", "running", "awaiting_approval", "paused"]);

export interface MissionNode { id: string; pos: Vec3; size: number; color: string; active: boolean; mission: Mission }

/**
 * Missions on a slow spiral: active missions in the inner ring (nearest you), finished ones further
 * out by age. Newest first within each group.
 */
export function layoutMissions(missions: Mission[]): MissionNode[] {
  const sorted = [...missions].sort((a, b) => {
    const act = Number(ACTIVE.has(b.status)) - Number(ACTIVE.has(a.status));
    return act !== 0 ? act : b.created_at.localeCompare(a.created_at);
  }).slice(0, MAX_MISSIONS);
  return sorted.map((m, i) => {
    const t = i * 2.399963;                  // golden angle: even spread, no overlaps
    const r = 1.9 + Math.sqrt(i) * 1.3;
    const y = Math.sin(i * 1.7) * 0.45;
    return {
      id: m.id, mission: m, active: ACTIVE.has(m.status), color: MISSION_COLOR[m.status] ?? "#94a3b8",
      pos: [Math.cos(t) * r, y, Math.sin(t) * r],
      size: 0.16 + Math.min(m.steps.length, 12) * 0.012,
    };
  });
}

export interface StepNode { step: MissionStep; pos: Vec3; color: string; gate: boolean; verify: boolean }

/** The selected mission's execution path: steps in order on an arc rising from the mission node. */
export function layoutSteps(origin: Vec3, steps: MissionStep[]): StepNode[] {
  // the path rises from the mission and arcs inward over the centre, so it stays in view
  const n = steps.length;
  const inward: Vec3 = [-origin[0] * 0.55, 0, -origin[2] * 0.55];
  const len = Math.hypot(origin[0], origin[2]) || 1;
  const side: Vec3 = [-origin[2] / len, 0, origin[0] / len];
  return steps.map((s, i) => {
    const k = n <= 1 ? 0.5 : i / (n - 1);
    const sway = Math.sin(k * Math.PI * 2) * 0.45;
    return {
      step: s, color: STEP_COLOR[s.status] ?? "#475569", gate: s.kind === "approval", verify: s.kind === "verify",
      pos: [
        origin[0] + inward[0] * k + side[0] * sway,
        origin[1] + 0.9 + Math.sin(k * Math.PI) * 1.1 + k * 0.4,
        origin[2] + inward[2] * k + side[2] * sway,
      ],
    };
  });
}

/**
 * Scale that fills the framed stage: the spiral's outer radius becomes ~4 units, so a few missions
 * are drawn larger (up to 1.8x) and many missions shrink to fit.
 */
export function fitScale(nodes: MissionNode[], radius = 4, max = 1.8): number {
  const maxR = nodes.reduce((m, n) => Math.max(m, Math.hypot(n.pos[0], n.pos[2])), 0);
  return maxR > 0 ? Math.min(max, radius / maxR) : 1;
}

/** Share of the path that is finished (done or skipped steps), for the lit part of the path. */
export function pathProgress(steps: MissionStep[]): number {
  if (!steps.length) return 0;
  return steps.filter((s) => s.status === "done" || s.status === "skipped").length / steps.length;
}
