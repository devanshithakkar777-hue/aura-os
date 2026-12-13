/** Simulation Chamber layout: the dry-run plan as a ghost path. Pure and tested. */
import type { SimStep, Simulation } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";
import { sharedValue } from "../selection";

/** The current dry run on the Simulation Lab page (null = none yet), whether one is being planned, and the picked step. */
export const simData = sharedValue<{ sim: Simulation | null; busy: boolean }>({ sim: null, busy: false });
export const simSelection = sharedValue<number | null>(null);

export const DECISION_COLOR: Record<string, string> = {
  model: "#38cfff", auto: "#34d399", queue: "#fbbf24", denied: "#ff6b6b", needs_connection: "#ff6b6b",
};
const RISK_LEVEL: Record<string, number> = { none: 0, low: 1, medium: 2, high: 3, critical: 4 };

export interface SimNode { step: SimStep; pos: Vec3; color: string; gate: boolean; blocked: boolean; risk: number }

/** Steps zig-zag forward across the chamber floor, so long plans stay in view. */
export function layoutSimulation(steps: SimStep[]): SimNode[] {
  const n = steps.length;
  const cols = Math.max(1, Math.min(5, n));
  return steps.map((s, i) => {
    const row = Math.floor(i / cols), col = i % cols;
    const c = row % 2 ? cols - 1 - col : col;            // snake, so the path never jumps back across
    const x = (c - (cols - 1) / 2) * 1.35;
    const z = -1.2 + row * 1.35 - (Math.ceil(n / cols) - 1) * 0.67;
    return {
      step: s, pos: [x, 0.35, z], color: DECISION_COLOR[s.decision ?? "model"] ?? "#a5b4fc",
      gate: s.decision === "queue", blocked: s.decision === "denied" || s.decision === "needs_connection",
      risk: RISK_LEVEL[s.risk] ?? 0,
    };
  });
}

/** Where a run would stop: index of the first step that would be blocked, or null if it can run through. */
export function firstBlock(nodes: SimNode[]): number | null {
  const i = nodes.findIndex((n) => n.blocked);
  return i < 0 ? null : i;
}
