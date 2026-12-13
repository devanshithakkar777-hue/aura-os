import { describe, expect, it } from "vitest";
import { layoutSkills, skillColor, successRate } from "../scenes/forge/layout";
import { firstBlock, layoutSimulation } from "../scenes/simulation/layout";
import { viewFor } from "../scenes/view";
import type { SimStep, Skill } from "../../lib/types";

const skill = (id: string, runs: number, successes: number, steps = 3, created_at = "2026-12-01"): Skill =>
  ({ id, runs, successes, created_at, version: 1, name: id, plan: { steps: Array(steps).fill({}) } } as unknown as Skill);
const step = (idx: number, decision: string | null, risk = "none"): SimStep =>
  ({ idx, title: `s${idx}`, kind: "tool", agent_id: "research", agent: "Research", tool: null, arguments: {}, decision, reason: "", risk });

describe("Creation Chamber", () => {
  it("success comes from real runs only", () => {
    expect(successRate({ runs: 0, successes: 0 })).toBeNull();
    expect(successRate({ runs: 4, successes: 3 })).toBe(0.75);
    expect(skillColor(null)).not.toBe(skillColor(1));
    expect(skillColor(0.9)).not.toBe(skillColor(0.2));
  });
  it("places skills in a stable ring; bigger plans make taller crystals", () => {
    const a = layoutSkills([skill("b", 0, 0, 2, "2026-12-02"), skill("a", 2, 2, 9)]);
    expect(a.map((n) => n.id)).toEqual(["a", "b"]);
    expect(a[0].height).toBeGreaterThan(a[1].height);
    expect(a[1].success).toBeNull();
  });
});

describe("Simulation Chamber", () => {
  const steps = [step(1, "model"), step(2, "queue", "medium"), step(3, "denied", "high"), step(4, "auto")];
  it("marks approvals and blocks from the real dry-run decisions", () => {
    const n = layoutSimulation(steps);
    expect(n.map((x) => [x.gate, x.blocked])).toEqual([[false, false], [true, false], [false, true], [false, false]]);
    expect(firstBlock(n)).toBe(2);
    expect(firstBlock(layoutSimulation([step(1, "auto")]))).toBeNull();
  });
  it("keeps long plans on the floor in a snake", () => {
    const n = layoutSimulation(Array.from({ length: 12 }, (_, i) => step(i + 1, "model")));
    for (const x of n) expect(Math.abs(x.pos[0])).toBeLessThan(3);
    // consecutive steps are always neighbours
    for (let i = 1; i < n.length; i++) expect(Math.hypot(n[i].pos[0] - n[i - 1].pos[0], n[i].pos[2] - n[i - 1].pos[2])).toBeLessThan(1.5);
  });
  it("both screens have their own environment", () => {
    expect(viewFor("skills", [], true)).toBe("forge");
    expect(viewFor("simulation", [], true)).toBe("simulation");
  });
});
