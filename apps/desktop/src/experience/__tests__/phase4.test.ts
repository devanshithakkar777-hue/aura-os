import { describe, expect, it } from "vitest";
import { layoutEntities, neighbours, sectorCentres } from "../scenes/knowledge/layout";
import { layoutWorkspaces, pillarHeight } from "../scenes/digital/layout";
import { viewFor } from "../scenes/view";
import { diffSignals, type Snapshot } from "../signals";
import type { Entity, Relation, WorkspaceT } from "../../lib/types";

const ent = (id: string, type: Entity["type"], confirmed = true, mentions = 0): Entity =>
  ({ id, type, confirmed, mentions, name: id, notes: "", source: "manual" } as unknown as Entity);
const rel = (id: string, a: string, b: string): Relation => ({ id, source_id: a, target_id: b, kind: "knows", confirmed: true } as unknown as Relation);
const ws = (id: string, active = false, counts = { missions: 0, tasks: 0, conversations: 0 }, archived = false): WorkspaceT =>
  ({ id, name: id, color: "#8b5cf6", active, archived, counts, folder: null } as unknown as WorkspaceT);

describe("Knowledge Universe", () => {
  const es = [ent("asha", "person"), ent("ravi", "person", false), ent("biziq", "project", true, 40), ent("pune", "place")];
  it("groups each type into its own constellation, stable whatever the order", () => {
    const a = layoutEntities(es), b = layoutEntities([...es].reverse());
    expect(Object.fromEntries(a.map((n) => [n.id, n.pos]))).toEqual(Object.fromEntries(b.map((n) => [n.id, n.pos])));
    expect(sectorCentres(a).map((s) => s.type).sort()).toEqual(["person", "place", "project"]);
  });
  it("keeps unconfirmed items marked and sizes by mentions", () => {
    const n = Object.fromEntries(layoutEntities(es).map((x) => [x.id, x]));
    expect(n.ravi.confirmed).toBe(false);
    expect(n.biziq.size).toBeGreaterThan(n.asha.size);
  });
  it("finds the direct links of the selected item", () => {
    const rs = [rel("r1", "asha", "biziq"), rel("r2", "pune", "asha"), rel("r3", "ravi", "pune")];
    expect([...neighbours("asha", rs)].sort()).toEqual(["biziq", "pune"]);
    expect(neighbours(null, rs).size).toBe(0);
  });
});

describe("Digital Environment", () => {
  it("draws only live workspaces, the active one raised", () => {
    const nodes = layoutWorkspaces([ws("a"), ws("b", true), ws("old", false, undefined, true)]);
    expect(nodes.map((n) => n.id)).toEqual(["a", "b"]);
    expect(nodes[1].pos[1]).toBeGreaterThan(nodes[0].pos[1]);
  });
  it("pillars follow real counts; zero stays flat", () => {
    const [n] = layoutWorkspaces([ws("a", false, { missions: 12, tasks: 0, conversations: 3 })]);
    expect(n.pillars.map((p) => p.count)).toEqual([12, 0, 3]);
    expect(pillarHeight(0)).toBeLessThan(pillarHeight(1));
    expect(pillarHeight(300)).toBeGreaterThan(pillarHeight(3));
  });
  it("both screens have their own environment", () => {
    expect(viewFor("world", [], true)).toBe("knowledge");
    expect(viewFor("workspaces", [], true)).toBe("digital-env");
  });
});

describe("switching workspace is a context change", () => {
  const snap = (workspace: string | null): Snapshot => ({
    ready: true, screen: "workspaces", chatOpen: false, settingsOpen: false, raw: "idle", visual: "idle", missions: {},
    approvals: [], routeKey: null, routePrimary: null, routeSupporting: 0, online: true, workspace,
  });
  it("plays the workspace cue on switch, not on re-render", () => {
    expect(diffSignals(snap(null), snap("w1")).map((s) => s.id)).toEqual(["workspace.enter"]);
    expect(diffSignals(snap("w1"), snap("w1"))).toEqual([]);
  });
});
