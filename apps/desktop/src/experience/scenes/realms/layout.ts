/** Layouts for the Phase 6 environments. Pure: everything comes from the records passed in. */
import type { Connector, Evolution, Memory, Metrics, Policy, Profile, Suggestion, Task } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";

// ---- Task Deck --------------------------------------------------------------------------------
export const LANES = ["todo", "in_progress", "done"] as const;
export const PRIORITY_COLOR = { high: "#ff6b8b", medium: "#fbbf24", low: "#38cfff" } as const;
export interface TaskNode { task: Task; pos: Vec3; lane: number; overdue: boolean; color: string }

/** Three lanes (to do, doing, done), newest at the front; at most 14 cards per lane are drawn. */
export function layoutTasks(tasks: Task[], today: string): TaskNode[] {
  const out: TaskNode[] = [];
  LANES.forEach((lane, li) => {
    const list = tasks.filter((t) => t.status === lane)
      .sort((a, b) => (PRI[b.priority] - PRI[a.priority]) || b.created_at.localeCompare(a.created_at)).slice(0, 14);
    list.forEach((t, i) => out.push({
      task: t, lane: li, color: PRIORITY_COLOR[t.priority] ?? "#38cfff",
      overdue: t.status !== "done" && !!t.due_date && t.due_date < today,
      pos: [(li - 1) * 2.3, 0.3 + i * 0.22, 1.4 - i * 0.35],
    }));
  });
  return out;
}
const PRI = { high: 3, medium: 2, low: 1 } as const;

// ---- Memory Archive ---------------------------------------------------------------------------
export interface MemoryNode { memory: Memory; pos: Vec3; expired: boolean; hue: string }
const KIND_HUES = ["#c69bff", "#38cfff", "#56f0c3", "#fbbf24", "#ff9bb5", "#7c9cff"];
export function kindHue(kind: string): string {
  let h = 0; for (const c of kind) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return KIND_HUES[h % KIND_HUES.length];
}
/** A rising helix: newest memories at the bottom (nearest), older ones climb away. Max 120 drawn. */
export function layoutMemories(items: Memory[], now: string): MemoryNode[] {
  return [...items].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 120).map((m, i) => {
    const a = i * 0.55;
    return {
      memory: m, hue: kindHue(m.kind), expired: !!m.expires_at && m.expires_at < now,
      pos: [Math.cos(a) * 2.2, -0.6 + i * 0.07, Math.sin(a) * 2.2],
    };
  });
}

// ---- Control Vault ----------------------------------------------------------------------------
export const PERMISSION_RING: Record<string, { r: number; color: string; label: string }> = {
  automatic: { r: 1.5, color: "#34d399", label: "automatic" },
  approval: { r: 2.4, color: "#fbbf24", label: "asks you first" },
  connection: { r: 3.2, color: "#38cfff", label: "needs an account" },
  restricted: { r: 4.0, color: "#ff6b6b", label: "restricted" },
};
export interface LockNode { policy: Policy; pos: Vec3; color: string }
/** Every tool sits on the ring of its permission level: the further out, the more guarded. */
export function layoutPolicies(policies: Policy[]): LockNode[] {
  const out: LockNode[] = [];
  for (const [perm, ring] of Object.entries(PERMISSION_RING)) {
    const list = policies.filter((p) => p.permission === perm).sort((a, b) => a.tool.localeCompare(b.tool));
    list.forEach((p, i) => {
      const a = (i / Math.max(1, list.length)) * Math.PI * 2 + ring.r;
      out.push({ policy: p, color: ring.color, pos: [Math.cos(a) * ring.r, 0.1, Math.sin(a) * ring.r] });
    });
  }
  return out;
}

// ---- Engine Room ------------------------------------------------------------------------------
export interface Gauge { key: string; label: string; value: number | null }
/** Fill levels (0..1) from measured metrics. Unknown stays null (drawn empty and labelled n/a). */
export function engineGauges(m: Metrics | null): Gauge[] {
  const g = m?.gpus[0];
  const pct = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? null : Math.max(0, Math.min(1, v / 100)));
  return [
    { key: "cpu", label: "CPU", value: pct(m?.cpu_pct) },
    { key: "ram", label: "RAM", value: pct(m?.ram_pct) },
    { key: "gpu", label: "GPU", value: pct(g?.utilization_pct) },
    { key: "vram", label: "VRAM", value: g && g.vram_total_mb && g.vram_used_mb != null ? Math.min(1, g.vram_used_mb / g.vram_total_mb) : null },
    { key: "disk", label: "Disk", value: m && m.disk_total_gb ? Math.min(1, (m.disk_total_gb - m.disk_free_gb) / m.disk_total_gb) : null },
  ];
}

// ---- Connection Hub ---------------------------------------------------------------------------
export interface SpokeNode { connector: Connector; pos: Vec3 }
export function layoutConnectors(list: Connector[]): SpokeNode[] {
  return list.map((c, i) => {
    const a = (i / Math.max(1, list.length)) * Math.PI * 2 - Math.PI / 2;
    return { connector: c, pos: [Math.cos(a) * 3, 0.4, Math.sin(a) * 3] };
  });
}

// ---- Identity ---------------------------------------------------------------------------------
export interface Facet { key: string; label: string; items: string[] }
/** The parts of your profile AURA uses, each a ring of its real entries. */
export function profileFacets(p: Profile | null): Facet[] {
  if (!p) return [];
  return [
    { key: "goals", label: "goals", items: p.goals ?? [] },
    { key: "projects", label: "projects", items: p.projects ?? [] },
    { key: "skills", label: "skills", items: p.skills ?? [] },
    { key: "languages", label: "languages", items: p.languages ?? [] },
    { key: "preferences", label: "preferences", items: p.preferences ?? [] },
  ];
}

// ---- Dream Observatory ------------------------------------------------------------------------
export interface WeekBar { week: string; pos: Vec3; done: number; rate: number | null }
/** Past weeks as an arc of columns: height = missions completed, colour = success rate. */
export function layoutWeeks(ev: Evolution | null): WeekBar[] {
  const weeks = ev?.weeks ?? [];
  return weeks.map((w, i) => {
    const a = Math.PI * (0.15 + (0.7 * i) / Math.max(1, weeks.length - 1));
    return { week: w.week, done: w.missions_completed, rate: w.success_rate, pos: [-Math.cos(a) * 4, 0, -Math.sin(a) * 2.6] };
  });
}
export interface DreamNode { suggestion: Suggestion; pos: Vec3; color: string }
const SUGGESTION_COLOR: Record<string, string> = { pending: "#e25cff", accepted: "#34d399", rejected: "#64748b", dismissed: "#64748b" };
export function layoutDreams(list: Suggestion[]): DreamNode[] {
  return list.slice(0, 24).map((s, i) => {
    const a = i * 2.399963;
    const r = 0.6 + Math.sqrt(i) * 0.5;
    return { suggestion: s, color: SUGGESTION_COLOR[s.status] ?? "#a5b4fc", pos: [Math.cos(a) * r, 2.2 + Math.sin(i * 1.3) * 0.35, Math.sin(a) * r * 0.6] };
  });
}
