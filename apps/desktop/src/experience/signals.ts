import type { AuraEventId, AuraEventDetail } from "./events";
import type { CoreState } from "../lib/types";
import type { VisualState } from "./coreState";

/** A compact, comparable picture of the app state the experience layer reacts to. */
export interface Snapshot {
  ready: boolean;                                  // first real data has arrived
  screen: string;
  chatOpen: boolean;
  settingsOpen: boolean;
  raw: CoreState;
  visual: VisualState;
  /** agent = the agent on the mission's running step, if any */
  missions: Record<string, { status: string; done: number; agent?: string | null }>;
  approvals: string[];
  routeKey: string | null;                         // changes on every routed chat turn
  routePrimary: string | null;
  routeSupporting: number;
  online: boolean;
  /** active workspace id (null = Everything) */
  workspace?: string | null;
}

export type Signal = { id: AuraEventId; detail?: AuraEventDetail };

const ENDED_WARN = new Set(["partial", "blocked"]);

/**
 * Turns two snapshots into semantic events. Pure, so it is unit-tested.
 * Nothing fires until the first real data has loaded, so old missions don't "complete" on start-up.
 */
export function diffSignals(prev: Snapshot | null, next: Snapshot): Signal[] {
  if (!prev || !prev.ready || !next.ready) return [];
  const out: Signal[] = [];

  if (prev.screen !== next.screen) {
    out.push({ id: next.screen === "workspaces" ? "workspace.enter" : "nav.transition", detail: { env: next.screen } });
  }
  // switching the active workspace is entering another context
  if (prev.workspace !== undefined && next.workspace !== undefined && prev.workspace !== next.workspace) {
    out.push({ id: "workspace.enter", detail: { note: next.workspace ?? "everything" } });
  }
  if (prev.chatOpen !== next.chatOpen) out.push({ id: next.chatOpen ? "panel.open" : "panel.close" });
  if (prev.settingsOpen !== next.settingsOpen) out.push({ id: next.settingsOpen ? "panel.open" : "panel.close" });

  // interaction stages (typed chat; voice cues come straight from the voice pipeline)
  if (prev.raw !== next.raw) {
    if (next.raw === "thinking") out.push({ id: "intel.thinking" });
    if (next.raw === "error") out.push({ id: "notify.error" });
  }
  if (prev.visual !== "planning" && next.visual === "planning") out.push({ id: "intel.planning" });

  // routing: which specialist took the turn
  if (next.routeKey && next.routeKey !== prev.routeKey) {
    out.push({ id: "intel.agent_activate", detail: { note: next.routePrimary ?? undefined } });
    if (next.routeSupporting > 0) out.push({ id: "intel.agent_handoff" });
  }

  // missions
  let approvalAnnounced = false;
  for (const [id, m] of Object.entries(next.missions)) {
    const before = prev.missions[id];
    if (!before) { out.push({ id: "mission.created" }); continue; }
    if (before.status === m.status) {
      if (m.done > before.done && m.status === "running") out.push({ id: "mission.checkpoint" });
      // the work passed from one specialist to another inside a running mission
      if (m.status === "running" && before.agent && m.agent && before.agent !== m.agent) out.push({ id: "intel.agent_handoff", detail: { note: m.agent } });
      continue;
    }
    if (m.status === "running" && before.status === "planning") out.push({ id: "mission.started" });
    else if (m.status === "running" && before.status === "awaiting_approval") out.push({ id: "mission.approval_granted" });
    else if (m.status === "awaiting_approval") { out.push({ id: "mission.approval_required" }); approvalAnnounced = true; }
    else if (m.status === "completed") out.push({ id: "mission.completed" });
    else if (m.status === "failed") out.push({ id: "mission.failed" });
    else if (ENDED_WARN.has(m.status)) out.push({ id: "notify.warning", detail: { note: `Mission ${m.status}` } });
  }

  // approval cards from chat tools (missions announce their own above)
  const known = new Set(prev.approvals);
  if (!approvalAnnounced && next.approvals.some((a) => !known.has(a))) out.push({ id: "notify.approval" });

  if (!prev.online && next.online) out.push({ id: "intel.activate" });
  return out;
}

/** Outcome flashes the core shows briefly after a real event. */
export function transientFor(signals: Signal[]): "completed" | "error" | null {
  if (signals.some((s) => s.id === "mission.failed")) return "error";
  if (signals.some((s) => s.id === "mission.completed")) return "completed";
  return null;
}
