import { describe, expect, it } from "vitest";
import { fitScale, layoutMissions, layoutSteps, MAX_MISSIONS, pathProgress } from "../scenes/operations/layout";
import { agentStats, busyAgents, collaborationEdges, layoutAgents } from "../scenes/intelligence/layout";
import { universeFor, viewFor } from "../scenes/view";
import { diffSignals, type Snapshot } from "../signals";
import { parseExperience } from "../settings";
import type { Agent, Mission, MissionStep } from "../../lib/types";

const step = (idx: number, agent_id: string, status: MissionStep["status"], extra: Partial<MissionStep> = {}): MissionStep => ({
  id: `s${idx}-${agent_id}`, mission_id: "m", idx, title: `Step ${idx}`, kind: "analyse", agent_id, status, attempts: 1,
  approval_id: null, artifact: null, error: "", finished_at: null, instructions: "", output: "", provider: null, started_at: null, ...extra,
} as MissionStep);
const mission = (id: string, status: Mission["status"], created_at: string, steps: MissionStep[] = []): Mission => ({
  id, status, created_at, steps, title: id, objective: "", kind: "general", progress: 0, plan: {}, receipt: {},
  conversation_id: null, error: "", finished_at: null, skill_id: null, started_at: null, updated_at: created_at, workspace_dir: "", workspace_id: null,
} as unknown as Mission);
const agent = (id: string, category: string, activity_count = 0): Agent => ({ id, category, activity_count, name: id } as unknown as Agent);

describe("Operations Universe layout", () => {
  const ms = [
    mission("old-done", "completed", "2026-12-01T10:00:00"),
    mission("new-done", "completed", "2026-12-08T10:00:00"),
    mission("running", "running", "2026-12-02T10:00:00"),
  ];
  it("puts active missions nearest the centre, then newest first", () => {
    expect(layoutMissions(ms).map((n) => n.id)).toEqual(["running", "new-done", "old-done"]);
  });
  it("is deterministic and never overlaps the centre", () => {
    const a = layoutMissions(ms), b = layoutMissions([...ms].reverse());
    expect(a.map((n) => n.pos)).toEqual(b.map((n) => n.pos));
    for (const n of a) expect(Math.hypot(n.pos[0], n.pos[2])).toBeGreaterThan(1.8);
  });
  it("caps how many missions are drawn and fits them on stage", () => {
    const many = Array.from({ length: 40 }, (_, i) => mission(`m${i}`, "completed", `2026-12-0${(i % 9) + 1}T00:00:00`));
    const nodes = layoutMissions(many);
    expect(nodes).toHaveLength(MAX_MISSIONS);
    const k = fitScale(nodes);
    expect(k).toBeLessThan(1);
    for (const n of nodes) expect(Math.hypot(n.pos[0], n.pos[2]) * k).toBeLessThanOrEqual(4.0001);
    expect(fitScale(nodes.slice(0, 1))).toBe(1.8);
    expect(fitScale([])).toBe(1);
  });
  it("lays steps out in order and marks gates and verification", () => {
    const steps = [step(1, "research", "done"), step(2, "founder", "waiting", { kind: "approval" }), step(3, "developer", "pending", { kind: "verify" })];
    const nodes = layoutSteps([0, 0, 0], steps);
    expect(nodes.map((n) => [n.gate, n.verify])).toEqual([[false, false], [true, false], [false, true]]);
    expect(pathProgress(steps)).toBeCloseTo(1 / 3);
    expect(pathProgress([])).toBe(0);
  });
});

describe("Intelligence Lab data", () => {
  const steps = [step(1, "research", "done"), step(2, "developer", "done", { attempts: 3 }), step(3, "research", "failed"), step(4, "research", "running")];
  const ms = [mission("m1", "running", "2026-12-08T00:00:00", steps)];
  it("links agents only by real handoffs, weighted by count", () => {
    expect(collaborationEdges(ms)).toEqual([{ a: "developer", b: "research", weight: 2 }]);
  });
  it("computes performance from mission records only", () => {
    const r = agentStats("research", ms);
    expect(r).toMatchObject({ stepsDone: 1, stepsFailed: 1, stepsTotal: 3, retries: 0, successRate: 0.5 });
    expect(r.current).toMatchObject({ missionId: "m1", status: "running" });
    expect(agentStats("developer", ms).retries).toBe(2);
    expect(agentStats("nobody", ms)).toMatchObject({ stepsTotal: 0, successRate: null, current: null });
  });
  it("knows who is working right now", () => expect([...busyAgents(ms)]).toEqual(["research"]));
  it("groups agents into category lobes, sized by activity", () => {
    const nodes = layoutAgents([agent("a", "Career", 0), agent("b", "Career", 500), agent("c", "Engineering", 3)]);
    expect(new Set(nodes.filter((n) => n.category === "Career").map((n) => n.shape)).size).toBe(1);
    const [a, b] = nodes.filter((n) => n.category === "Career");
    expect(b.size).toBeGreaterThan(a.size);
  });
});

describe("3D or list view per screen", () => {
  it("built screens show their environment unless you chose the list", () => {
    expect(viewFor("missions", [], true)).toBe("operations");
    expect(viewFor("agents", [], true)).toBe("intelligence");
    expect(viewFor("missions", ["missions"], true)).toBe("backdrop");
    expect(viewFor("command", ["command"], true)).toBe("core");
  });
  it("the list choice and missing WebGL fall back", () => {
    expect(viewFor("tasks", ["tasks"], true)).toBe("backdrop");
    expect(universeFor("missions", [], false)).toBe(false);
  });
  it("keeps the list-view choice in settings", () => {
    expect(parseExperience({ listView: ["missions", 4] }).listView).toEqual(["missions"]);
    expect(parseExperience({}).listView).toEqual([]);
  });
});

describe("handoffs inside a mission make a sound", () => {
  const snap = (agentId: string | null, status = "running"): Snapshot => ({
    ready: true, screen: "missions", chatOpen: false, settingsOpen: false, raw: "idle", visual: "executing",
    missions: { m1: { status, done: 1, agent: agentId } }, approvals: [], routeKey: null, routePrimary: null, routeSupporting: 0, online: true,
  });
  it("fires when the running step moves to another agent", () => {
    expect(diffSignals(snap("research"), snap("developer")).map((s) => s.id)).toContain("intel.agent_handoff");
  });
  it("stays quiet between steps or for the same agent", () => {
    expect(diffSignals(snap("research"), snap(null)).map((s) => s.id)).not.toContain("intel.agent_handoff");
    expect(diffSignals(snap("research"), snap("research"))).toEqual([]);
  });
});
