import { describe, expect, it } from "vitest";
import { deriveVisualState, STATE_LOOK, VISUAL_STATES, type CoreInputs } from "../coreState";
import { diffSignals, transientFor, type Snapshot } from "../signals";
import { AURA_EVENTS } from "../events";
import { gate } from "../audio/gate";
import { SOUNDS, PRELOAD } from "../audio/sounds";
import { partEnd, prng, recipeLength, shapeFor } from "../audio/synth";
import {
  applyProfile, DEFAULT_AUDIO, parseAudio, parseExperience, profileModified, PROFILES, SOUND_CATEGORIES, type AudioSettings,
} from "../settings";
import { ENVIRONMENTS } from "../scenes/registry";
import { QUALITY, stepQuality } from "../quality";

const base: CoreInputs = { raw: "idle", halted: false, online: true, pendingApprovals: 0, missions: [], transient: null };

describe("core visual state comes from real state", () => {
  it("is idle with nothing going on", () => expect(deriveVisualState(base)).toBe("idle"));
  it("shows the emergency stop as error", () => expect(deriveVisualState({ ...base, halted: true })).toBe("error"));
  it("your conversation beats background work", () => {
    const busy = { ...base, pendingApprovals: 2, missions: [{ status: "running" as const }] };
    expect(deriveVisualState({ ...busy, raw: "listening" })).toBe("listening");
    expect(deriveVisualState({ ...busy, raw: "speaking" })).toBe("speaking");
    expect(deriveVisualState({ ...busy, raw: "thinking" })).toBe("thinking");
  });
  it("anything that needs you beats work AURA can finish alone", () => {
    expect(deriveVisualState({ ...base, pendingApprovals: 1, missions: [{ status: "running" }] })).toBe("awaiting_approval");
    expect(deriveVisualState({ ...base, missions: [{ status: "awaiting_approval" }, { status: "planning" }] })).toBe("awaiting_approval");
  });
  it("maps mission statuses", () => {
    expect(deriveVisualState({ ...base, missions: [{ status: "planning" }] })).toBe("planning");
    expect(deriveVisualState({ ...base, missions: [{ status: "running" }] })).toBe("executing");
    expect(deriveVisualState({ ...base, missions: [{ status: "completed" }, { status: "failed" }] })).toBe("idle");
  });
  it("shows outcome flashes only when nothing else is happening", () => {
    expect(deriveVisualState({ ...base, transient: "completed" })).toBe("completed");
    expect(deriveVisualState({ ...base, transient: "completed", missions: [{ status: "running" }] })).toBe("executing");
    expect(deriveVisualState({ ...base, transient: "error" })).toBe("error");
  });
  it("every state has a distinct look and label", () => {
    expect(VISUAL_STATES).toHaveLength(9);
    expect(new Set(VISUAL_STATES.map((s) => STATE_LOOK[s].label)).size).toBe(9);
    expect(STATE_LOOK.idle.flicker).toBe(0);
  });
});

const snap = (p: Partial<Snapshot> = {}): Snapshot => ({
  ready: true, screen: "command", chatOpen: false, settingsOpen: false, raw: "idle", visual: "idle", missions: {}, approvals: [],
  routeKey: null, routePrimary: null, routeSupporting: 0, online: true, ...p,
});
const ids = (a: Snapshot | null, b: Snapshot) => diffSignals(a, b).map((s) => s.id);

describe("signals turn state changes into events", () => {
  it("fires nothing before the first real data, so old missions don't 'complete' at start-up", () => {
    expect(ids(null, snap({ missions: { m: { status: "completed", done: 3 } } }))).toEqual([]);
    expect(ids(snap({ ready: false }), snap({ missions: { m: { status: "completed", done: 3 } } }))).toEqual([]);
  });
  it("navigation and panels", () => {
    expect(ids(snap(), snap({ screen: "missions" }))).toEqual(["nav.transition"]);
    expect(ids(snap(), snap({ screen: "workspaces" }))).toEqual(["workspace.enter"]);
    expect(ids(snap(), snap({ chatOpen: true }))).toEqual(["panel.open"]);
    expect(ids(snap({ settingsOpen: true }), snap())).toEqual(["panel.close"]);
  });
  it("mission lifecycle", () => {
    const m = (status: string, done = 0) => ({ missions: { a: { status, done } } });
    expect(ids(snap(), snap(m("planning")))).toEqual(["mission.created"]);
    expect(ids(snap(m("planning")), snap(m("running")))).toEqual(["mission.started"]);
    expect(ids(snap(m("running", 1)), snap(m("running", 2)))).toEqual(["mission.checkpoint"]);
    expect(ids(snap(m("running")), snap({ ...m("awaiting_approval"), approvals: ["x"] }))).toEqual(["mission.approval_required"]);
    expect(ids(snap(m("awaiting_approval")), snap(m("running")))).toEqual(["mission.approval_granted"]);
    expect(ids(snap(m("running")), snap(m("completed")))).toEqual(["mission.completed"]);
    expect(ids(snap(m("running")), snap(m("failed")))).toEqual(["mission.failed"]);
    expect(ids(snap(m("running")), snap(m("cancelled")))).toEqual([]);
    expect(ids(snap(m("running")), snap(m("partial")))).toEqual(["notify.warning"]);
  });
  it("chat approvals, thinking, routing, errors and coming online", () => {
    expect(ids(snap(), snap({ approvals: ["a1"] }))).toEqual(["notify.approval"]);
    expect(ids(snap(), snap({ raw: "thinking" }))).toEqual(["intel.thinking"]);
    expect(ids(snap(), snap({ raw: "error" }))).toEqual(["notify.error"]);
    expect(ids(snap(), snap({ routeKey: "1", routePrimary: "research", routeSupporting: 2 }))).toEqual(["intel.agent_activate", "intel.agent_handoff"]);
    expect(ids(snap({ routeKey: "1" }), snap({ routeKey: "1" }))).toEqual([]);
    expect(ids(snap({ online: false }), snap())).toEqual(["intel.activate"]);
  });
  it("transient outcome", () => {
    expect(transientFor([{ id: "mission.completed" }])).toBe("completed");
    expect(transientFor([{ id: "mission.completed" }, { id: "mission.failed" }])).toBe("error");
    expect(transientFor([{ id: "nav.transition" }])).toBeNull();
  });
});

describe("sound registry", () => {
  it("has a sound for every event, within limits", () => {
    for (const id of AURA_EVENTS) {
      const d = SOUNDS[id];
      expect(d, id).toBeDefined();
      expect(SOUND_CATEGORIES).toContain(d.category);
      expect(d.cooldown).toBeGreaterThan(0);
      const body = Math.max(...d.recipe.parts.map(partEnd));
      expect(body, `${id} is too long`).toBeLessThan(1.8);
      for (const p of d.recipe.parts) expect(p.g, `${id} gain`).toBeLessThanOrEqual(0.25);
    }
    for (const id of PRELOAD) expect(SOUNDS[id]).toBeDefined();
  });
  it("covers every category her spec lists", () => {
    const want = ["nav.transition", "panel.open", "panel.close", "workspace.enter", "ui.confirm", "ui.select", "ui.toggle_on", "ui.hover",
      "intel.activate", "intel.listen_start", "intel.listen_stop", "intel.thinking", "intel.planning", "intel.agent_activate",
      "intel.agent_handoff", "intel.task_complete", "mission.created", "mission.started", "mission.checkpoint", "mission.approval_required",
      "mission.approval_granted", "mission.completed", "mission.failed", "voice.wake", "voice.rec_start", "voice.rec_stop", "voice.stt_done",
      "voice.speak_start", "notify.alert", "notify.background_done", "notify.approval", "notify.error"];
    for (const w of want) expect(SOUNDS[w as keyof typeof SOUNDS], w).toBeDefined();
  });
  it("cues that must be heard in the background are flagged important", () => {
    for (const id of ["intel.activate", "voice.wake", "mission.approval_required", "mission.completed", "mission.failed", "notify.error"] as const) {
      expect(SOUNDS[id].important, id).toBe(true);
    }
    expect(SOUNDS["ui.select"].important).toBeFalsy();
  });
  it("errors use a timbre nothing else uses", () => {
    const square = Object.values(SOUNDS).filter((d) => d.recipe.parts.some((p) => !("kind" in p && p.kind === "noise") && (p as { wave?: string }).wave === "square"));
    expect(square.map((d) => d.id)).toEqual(["notify.error"]);
  });
  it("synthesis is deterministic and richness shapes the sound", () => {
    const a = prng(42), b = prng(42);
    expect([a(), a(), a()]).toEqual([b(), b(), b()]);
    const r = SOUNDS["mission.completed"].recipe;
    expect(recipeLength(r, "dry")).toBeLessThan(recipeLength(r, "rich"));
    expect(recipeLength(r, "rich")).toBeLessThan(recipeLength(r, "spatial"));
    expect(shapeFor(r, "rich")).toBe(r);
  });
});

const on: AudioSettings = { ...DEFAULT_AUDIO, enabled: true };
const ctx = { focused: true, now: 10_000, lastPlayed: undefined };

describe("audio gating", () => {
  it("never plays before sound is enabled, or when muted", () => {
    expect(gate(SOUNDS["intel.activate"], DEFAULT_AUDIO, ctx).play).toBe(false);
    expect(gate(SOUNDS["intel.activate"], { ...on, muteAll: true }, ctx).play).toBe(false);
    expect(gate(SOUNDS["intel.activate"], on, ctx).play).toBe(true);
  });
  it("respects category toggles and zero volume", () => {
    expect(gate(SOUNDS["ui.confirm"], { ...on, categories: { ...on.categories, interaction: false } }, ctx).play).toBe(false);
    expect(gate(SOUNDS["ui.confirm"], { ...on, volumes: { ...on.volumes, ui: 0 } }, ctx).play).toBe(false);
    expect(gate(SOUNDS["ui.confirm"], { ...on, volumes: { ...on.volumes, master: 0 } }, ctx).play).toBe(false);
  });
  it("profiles: Minimal plays essentials only, Immersive adds hover", () => {
    const minimal = applyProfile(on, "minimal");
    expect(gate(SOUNDS["ui.confirm"], minimal, ctx).play).toBe(true);
    expect(gate(SOUNDS["mission.completed"], minimal, ctx).play).toBe(true);
    expect(gate(SOUNDS["intel.thinking"], minimal, ctx).play).toBe(false);
    expect(gate(SOUNDS["nav.transition"], minimal, ctx).play).toBe(false);
    expect(minimal.ambient).toBe("off");
    expect(gate(SOUNDS["ui.hover"], applyProfile(on, "cinematic"), ctx).play).toBe(false);
    expect(gate(SOUNDS["ui.hover"], applyProfile(on, "immersive"), ctx).play).toBe(true);
    expect(applyProfile(on, "immersive").ambient).toBe("rich");
  });
  it("in the background only important cues play, and only if allowed", () => {
    const bg = { ...ctx, focused: false };
    expect(gate(SOUNDS["mission.approval_required"], on, bg).play).toBe(true);
    expect(gate(SOUNDS["ui.confirm"], on, bg).play).toBe(false);
    expect(gate(SOUNDS["mission.approval_required"], { ...on, alertsWhenUnfocused: false }, bg).play).toBe(false);
  });
  it("suppresses duplicates within the cooldown", () => {
    const d = SOUNDS["mission.completed"];
    expect(gate(d, on, { ...ctx, lastPlayed: ctx.now - 100 }).reason).toBe("duplicate");
    expect(gate(d, on, { ...ctx, lastPlayed: ctx.now - d.cooldown - 1 }).play).toBe(true);
  });
});

describe("settings", () => {
  it("defaults keep sound off", () => {
    expect(parseAudio({}).enabled).toBe(false);
    expect(parseExperience({}).quality).toBe("balanced");
  });
  it("migrates the old Reduced effects checkbox to Performance", () => {
    expect(parseExperience({}, true).quality).toBe("performance");
    expect(parseExperience({ quality: "immersive" }, true).quality).toBe("immersive");
  });
  it("survives corrupt values field by field", () => {
    const s = parseAudio({ enabled: "yes", volumes: { master: 7, ui: -1, voice: "x" }, profile: "nope", ambient: 3, customProfiles: [{ id: 1 }, null] });
    expect(s.enabled).toBe(false);
    expect(s.volumes.master).toBe(1);
    expect(s.volumes.ui).toBe(0);
    expect(s.volumes.voice).toBe(DEFAULT_AUDIO.volumes.voice);
    expect(s.profile).toBe("cinematic");
    expect(s.ambient).toBe("subtle");
    expect(s.customProfiles).toEqual([]);
  });
  it("custom profiles round-trip and apply", () => {
    const custom = { id: "custom_a", name: "Late night", base: "minimal", categories: { ...PROFILES.minimal.categories, voice: false },
      ambient: "off", volumes: { ...DEFAULT_AUDIO.volumes, master: 0.3 }, hover: false };
    const s = parseAudio({ customProfiles: [custom], profile: "custom_a" });
    expect(s.profile).toBe("custom_a");
    const applied = applyProfile(s, "custom_a");
    expect(applied.volumes.master).toBe(0.3);
    expect(applied.categories.voice).toBe(false);
    expect(profileModified(applied)).toBe(false);
    expect(profileModified({ ...applied, ambient: "rich" })).toBe(true);
  });
});

describe("environments and quality", () => {
  it("every screen has an environment; built ones are listed", () => {
    const envs = Object.values(ENVIRONMENTS);
    expect(envs).toHaveLength(14);
    expect(envs.filter((e) => e.status === "built").map((e) => e.id)).toEqual(["core", "operations", "intelligence", "knowledge", "digital-env", "forge", "simulation"]);
    expect(new Set(envs.map((e) => e.navDetune)).size).toBe(envs.length);
  });
  it("auto-adapt steps quality down and never below Performance", () => {
    expect(stepQuality("immersive", -1)).toBe("balanced");
    expect(stepQuality("balanced", -5)).toBe("performance");
    expect(stepQuality("balanced", 0)).toBe("balanced");
    expect(QUALITY.performance.bloom).toBe(false);
    expect(QUALITY.performance.particles).toBeLessThan(QUALITY.immersive.particles);
  });
});
