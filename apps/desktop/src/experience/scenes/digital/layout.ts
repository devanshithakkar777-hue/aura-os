/** Digital Environment layout: one platform per workspace on an arc. Pure and tested. */
import type { WorkspaceT } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";
import { sharedValue } from "../selection";

/** The workspace selected on the page or in 3D (null = "Everything"). */
export const workspaceSelection = sharedValue<string | null>(null);

export interface Pillar { key: "missions" | "tasks" | "conversations"; label: string; count: number; height: number }
export interface WorkspaceNode { id: string; pos: Vec3; color: string; active: boolean; pillars: Pillar[]; workspace: WorkspaceT }

const PILLARS: { key: Pillar["key"]; label: string }[] = [
  { key: "missions", label: "missions" }, { key: "tasks", label: "tasks" }, { key: "conversations", label: "chats" },
];

/** Pillar height from a real count: log scale so 3 and 300 both read, zero stays flat. */
export const pillarHeight = (n: number) => (n > 0 ? 0.12 + Math.log10(1 + n) * 0.55 : 0.02);

export function layoutWorkspaces(list: WorkspaceT[]): WorkspaceNode[] {
  const ws = list.filter((w) => !w.archived);
  const n = ws.length;
  const span = Math.min(Math.PI * 1.2, Math.max(0.6, n * 0.5));
  return ws.map((w, i) => {
    const k = n <= 1 ? 0.5 : i / (n - 1);
    const ang = -span / 2 + k * span;
    const r = 4.2;
    return {
      id: w.id, workspace: w, color: w.color, active: w.active,
      pos: [Math.sin(ang) * r, w.active ? 0.45 : 0, -Math.cos(ang) * r + 1.6],
      pillars: PILLARS.map((p) => { const c = w.counts?.[p.key] ?? 0; return { ...p, count: c, height: pillarHeight(c) }; }),
    };
  });
}
