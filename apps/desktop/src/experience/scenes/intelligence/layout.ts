/** Intelligence Lab layout and real per-agent statistics. Pure and unit-tested. */
import type { Agent, Mission } from "../../../lib/types";
import type { Vec3 } from "../operations/layout";

export interface AgentNode { id: string; pos: Vec3; category: string; shape: number; size: number; agent: Agent }

/**
 * Agents grouped by category into lobes around the orchestrator, like regions of one brain.
 * Size grows with the agent's real activity count (log scale).
 */
export function layoutAgents(agents: Agent[]): AgentNode[] {
  const cats = [...new Set(agents.map((a) => a.category || "Other"))].sort();
  const out: AgentNode[] = [];
  cats.forEach((cat, ci) => {
    const members = agents.filter((a) => (a.category || "Other") === cat);
    const theta = (ci / cats.length) * Math.PI * 2;
    // lobes ring the orchestrator facing you, like regions of one brain
    const lobe: Vec3 = [Math.cos(theta) * 3.0, Math.sin(theta) * 2.15 + 0.2, Math.sin(ci * 2.1) * 0.7];
    members.forEach((a, mi) => {
      const phi = (mi / Math.max(1, members.length)) * Math.PI * 2 + ci;
      const rr = members.length > 1 ? 0.62 : 0;
      out.push({
        id: a.id, agent: a, category: cat, shape: ci % 5,
        size: 0.17 + Math.min(0.16, Math.log10(1 + (a.activity_count ?? 0)) * 0.07),
        pos: [lobe[0] + Math.cos(phi) * rr, lobe[1] + Math.sin(phi) * rr * 0.8, lobe[2] + Math.sin(phi * 1.3) * 0.45],
      });
    });
  });
  return out;
}

export interface Edge { a: string; b: string; weight: number }

/**
 * Real collaboration: two agents are linked when one handed a mission over to the other
 * (consecutive steps of the same mission by different agents). Weight = number of handoffs.
 */
export function collaborationEdges(missions: Mission[]): Edge[] {
  const w = new Map<string, number>();
  for (const m of missions) {
    const steps = [...m.steps].sort((x, y) => x.idx - y.idx);
    for (let i = 1; i < steps.length; i++) {
      const p = steps[i - 1].agent_id, q = steps[i].agent_id;
      if (!p || !q || p === q) continue;
      const key = p < q ? `${p}|${q}` : `${q}|${p}`;
      w.set(key, (w.get(key) ?? 0) + 1);
    }
  }
  return [...w.entries()].map(([k, weight]) => { const [a, b] = k.split("|"); return { a, b, weight }; })
    .sort((x, y) => y.weight - x.weight);
}

export interface AgentStats {
  stepsDone: number; stepsFailed: number; stepsTotal: number; retries: number;
  current: { missionId: string; missionTitle: string; step: string; status: string } | null;
  successRate: number | null;
}

/** Performance from mission records only. Nothing is estimated; no steps means "no record yet". */
export function agentStats(agentId: string, missions: Mission[]): AgentStats {
  let done = 0, failed = 0, total = 0, retries = 0;
  let current: AgentStats["current"] = null;
  for (const m of missions) for (const s of m.steps) {
    if (s.agent_id !== agentId) continue;
    total += 1;
    if (s.status === "done") done += 1;
    if (s.status === "failed" || s.status === "blocked") failed += 1;
    retries += Math.max(0, s.attempts - 1);
    if (!current && (s.status === "running" || s.status === "waiting")) {
      current = { missionId: m.id, missionTitle: m.title, step: s.title, status: s.status };
    }
  }
  const ended = done + failed;
  return { stepsDone: done, stepsFailed: failed, stepsTotal: total, retries, current, successRate: ended ? done / ended : null };
}

/** Agents doing mission work right now (a running or waiting step). */
export function busyAgents(missions: Mission[]): Set<string> {
  const out = new Set<string>();
  for (const m of missions) for (const s of m.steps) if (s.status === "running" || s.status === "waiting") out.add(s.agent_id);
  return out;
}
