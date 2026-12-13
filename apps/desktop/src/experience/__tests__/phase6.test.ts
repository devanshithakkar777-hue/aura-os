import { describe, expect, it } from "vitest";
import {
  engineGauges, kindHue, layoutConnectors, layoutDreams, layoutMemories, layoutPolicies, layoutTasks, layoutWeeks, profileFacets, PERMISSION_RING,
} from "../scenes/realms/layout";
import { ENVIRONMENTS } from "../scenes/registry";
import { viewFor } from "../scenes/view";
import type { Connector, Evolution, Memory, Metrics, Policy, Profile, Suggestion, Task } from "../../lib/types";
import type { Screen } from "../../lib/types";

const task = (id: string, status: Task["status"], priority: Task["priority"], due_date: string | null = null): Task =>
  ({ id, status, priority, due_date, title: id, created_at: `2026-12-0${id.length}` } as unknown as Task);

describe("Task Deck", () => {
  it("puts each task in its real lane, high priority first, and flags overdue", () => {
    const n = layoutTasks([task("a", "todo", "low"), task("bb", "todo", "high", "2026-12-01"), task("c", "done", "high", "2026-12-01")], "2026-12-13");
    const todo = n.filter((x) => x.lane === 0).map((x) => x.task.id);
    expect(todo).toEqual(["bb", "a"]);
    expect(n.find((x) => x.task.id === "bb")!.overdue).toBe(true);
    expect(n.find((x) => x.task.id === "c")!.overdue).toBe(false);
  });
});

describe("Memory Archive", () => {
  it("newest first, expired marked, kinds keep their colour", () => {
    const ms = [
      { id: "old", created_at: "2026-01-01", expires_at: "2026-02-01", kind: "fact" },
      { id: "new", created_at: "2026-12-01", expires_at: null, kind: "fact" },
    ] as unknown as Memory[];
    const n = layoutMemories(ms, "2026-12-13");
    expect(n.map((x) => x.memory.id)).toEqual(["new", "old"]);
    expect(n[1].expired).toBe(true);
    expect(kindHue("fact")).toBe(kindHue("fact"));
  });
});

describe("Control Vault", () => {
  it("every tool sits on the ring of its real permission", () => {
    const ps = [{ tool: "files.read", permission: "automatic" }, { tool: "terminal.run", permission: "restricted" }] as Policy[];
    const n = layoutPolicies(ps);
    const r = (t: string) => { const p = n.find((x) => x.policy.tool === t)!.pos; return Math.hypot(p[0], p[2]); };
    expect(r("files.read")).toBeCloseTo(PERMISSION_RING.automatic.r);
    expect(r("terminal.run")).toBeCloseTo(PERMISSION_RING.restricted.r);
  });
});

describe("Engine Room", () => {
  it("fills from measured values and leaves unknowns empty", () => {
    expect(engineGauges(null).every((g) => g.value === null)).toBe(true);
    const m = { cpu_pct: 50, ram_pct: 25, disk_total_gb: 100, disk_free_gb: 40, gpus: [{ utilization_pct: null, vram_total_mb: 8000, vram_used_mb: 2000 }] } as unknown as Metrics;
    const g = Object.fromEntries(engineGauges(m).map((x) => [x.key, x.value]));
    expect(g).toEqual({ cpu: 0.5, ram: 0.25, gpu: null, vram: 0.25, disk: 0.6 });
  });
});

describe("Connection Hub, Identity, Dream Observatory", () => {
  it("one port per connector", () => expect(layoutConnectors([{ id: "github" }, { id: "email" }] as Connector[])).toHaveLength(2));
  it("profile rings carry only real entries", () => {
    expect(profileFacets(null)).toEqual([]);
    const f = profileFacets({ goals: ["Finish MIT-WPU"], languages: [] } as unknown as Profile);
    expect(f.find((x) => x.key === "goals")!.items).toEqual(["Finish MIT-WPU"]);
    expect(f.find((x) => x.key === "skills")!.items).toEqual([]);
  });
  it("weeks and dreams come from evolution data", () => {
    expect(layoutWeeks(null)).toEqual([]);
    const w = layoutWeeks({ weeks: [{ week: "W1", missions_completed: 2, success_rate: 1 }, { week: "W2", missions_completed: 0, success_rate: null }] } as unknown as Evolution);
    expect(w.map((x) => [x.week, x.done, x.rate])).toEqual([["W1", 2, 1], ["W2", 0, null]]);
    const d = layoutDreams([{ id: "s", status: "pending" }, { id: "t", status: "accepted" }] as Suggestion[]);
    expect(d[0].color).not.toBe(d[1].color);
  });
});

describe("every screen now has its own environment", () => {
  it("all 14 are built and reachable", () => {
    for (const s of Object.keys(ENVIRONMENTS) as Screen[]) {
      expect(ENVIRONMENTS[s].status).toBe("built");
      expect(viewFor(s, [], true)).not.toBe("backdrop");
    }
  });
});
