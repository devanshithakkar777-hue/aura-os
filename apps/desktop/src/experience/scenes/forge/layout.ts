/** Creation Chamber layout: one crystal per skill on a ring around the forge. Pure and tested. */
import type { Skill } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";
import { sharedValue } from "../selection";

/** Skills the Skill Forge page loaded, the selected skill, and how many completed missions could become skills. */
export const skillData = sharedValue<Skill[]>([]);
export const skillSelection = sharedValue<string | null>(null);

export interface SkillNode {
  id: string; pos: Vec3; skill: Skill; steps: number;
  /** completed share of real runs; null when never run */
  success: number | null;
  height: number; color: string;
}

export const successRate = (s: Pick<Skill, "runs" | "successes">): number | null => (s.runs > 0 ? s.successes / s.runs : null);

/** Untested skills are clear; proven ones glow green, shaky ones amber, failing ones red. */
export function skillColor(rate: number | null): string {
  if (rate === null) return "#c6d4ff";
  if (rate >= 0.8) return "#34d399";
  if (rate >= 0.5) return "#fbbf24";
  return "#ff6b6b";
}

export function layoutSkills(skills: Skill[]): SkillNode[] {
  const sorted = [...skills].sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id));
  const n = sorted.length;
  const r = n <= 6 ? 2.6 : 2.6 + (n - 6) * 0.12;
  return sorted.map((s, i) => {
    const a = (i / Math.max(n, 1)) * Math.PI * 2 + Math.PI / 2;
    const steps = Array.isArray((s.plan as { steps?: unknown[] }).steps) ? ((s.plan as { steps: unknown[] }).steps.length) : 0;
    const success = successRate(s);
    return {
      id: s.id, skill: s, steps, success, color: skillColor(success),
      height: 0.35 + Math.min(10, steps) * 0.06,
      pos: [Math.cos(a) * r, 0, Math.sin(a) * r],
    };
  });
}
