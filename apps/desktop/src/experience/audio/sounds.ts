/**
 * Sound Event Registry: every sound AURA can make, its category, when it plays and its recipe.
 *
 * Identity: all tonal cues share one harmonic world, D major with a Lydian lift (D, E, F#, A, plus
 * octaves), voiced as soft FM "glass" bells over sine bodies. Positive outcomes resolve upward to D,
 * approvals ask an open E-to-A question, failures fall to a minor colour, errors use a muted square
 * timbre nothing else uses, so each is recognisable without looking.
 */
import type { AuraEventId } from "../events";
import type { SoundCategory } from "../settings";
import type { Part, Recipe, Tone } from "./synth";

/** essential: Minimal plays it. standard: Cinematic and Immersive. rich: Immersive only. */
export type Tier = "essential" | "standard" | "rich";
export type Bus = "ui" | "notification" | "voice";

export interface SoundDef {
  id: AuraEventId;
  label: string;
  category: SoundCategory;
  bus: Bus;
  tier: Tier;
  /** Plays even when AURA is not the focused window (if "alerts when unfocused" is on). */
  important?: boolean;
  /** Minimum gap between two plays of this sound (duplicate suppression). */
  cooldown: number;
  recipe: Recipe;
}

const N = {
  D3: 146.83, A3: 220, Bb3: 233.08, D4: 293.66, F4: 349.23, A4: 440, Cs5: 554.37, D5: 587.33, E5: 659.25,
  Fs5: 739.99, A5: 880, D6: 1174.66, E6: 1318.51, Fs6: 1479.98, A6: 1760, D2: 73.42,
};

const bell = (f: number, at = 0, g = 0.1, d = 0.6, pan = 0, ratio = 2.0): Tone[] => [
  { f, at, a: 0.004, d, g, pan, fm: { ratio, index: 1.2 } },
  { f: f * 2, at, a: 0.003, d: d * 0.45, g: g * 0.25, pan },
];
const blip = (f: number, to: number, at = 0, d = 0.1, g = 0.12, pan = 0): Tone => ({ f, to, at, a: 0.004, d, g, pan });
const whoosh = (f: number, to: number, at = 0, d = 0.3, g = 0.15, a = 0.06): Part =>
  ({ kind: "noise", filter: "bandpass", f, to, at, a, d, g, q: 1.4 });
const tick = (at = 0, g = 0.04): Part => ({ kind: "noise", filter: "highpass", f: 5000, at, a: 0.001, d: 0.02, g });

const defs: SoundDef[] = [
  // ---------------------------------------------------------------- navigation
  { id: "nav.transition", label: "Screen transition", category: "navigation", bus: "ui", tier: "standard", cooldown: 150,
    recipe: { parts: [whoosh(380, 2200, 0, 0.32, 0.22, 0.08), { f: N.D3, to: N.A3, a: 0.05, d: 0.35, g: 0.1 }, ...bell(N.A5, 0.12, 0.04, 0.4)], reverb: 0.35 } },
  { id: "panel.open", label: "Panel opens", category: "navigation", bus: "ui", tier: "standard", cooldown: 120,
    recipe: { parts: [whoosh(900, 3000, 0, 0.18, 0.1, 0.03), blip(N.A5, N.E6, 0.02, 0.12, 0.07)], reverb: 0.2 } },
  { id: "panel.close", label: "Panel closes", category: "navigation", bus: "ui", tier: "standard", cooldown: 120,
    recipe: { parts: [whoosh(2600, 700, 0, 0.16, 0.08, 0.02), blip(N.E6, N.A5, 0.01, 0.12, 0.06)], reverb: 0.2 } },
  { id: "workspace.enter", label: "Entering a workspace", category: "navigation", bus: "ui", tier: "standard", cooldown: 300,
    recipe: { parts: [whoosh(300, 1800, 0, 0.5, 0.16, 0.12), { f: N.D2, to: N.D3, a: 0.15, d: 0.5, g: 0.16 },
      ...bell(N.D5, 0.18, 0.06, 0.6, -0.2), ...bell(N.A5, 0.28, 0.05, 0.6, 0.2)], reverb: 0.5 } },
  // ---------------------------------------------------------------- interaction
  { id: "ui.confirm", label: "Confirm", category: "interaction", bus: "ui", tier: "essential", cooldown: 80,
    recipe: { parts: [{ wave: "triangle", f: N.A5, a: 0.003, d: 0.09, g: 0.12 }, { wave: "triangle", f: N.D6, at: 0.06, a: 0.003, d: 0.15, g: 0.12 }], reverb: 0.15 } },
  { id: "ui.select", label: "Select", category: "interaction", bus: "ui", tier: "standard", cooldown: 60,
    recipe: { parts: [{ f: N.E6, a: 0.002, d: 0.05, g: 0.09 }, tick(0, 0.04)] } },
  { id: "ui.toggle_on", label: "Toggle on", category: "interaction", bus: "ui", tier: "essential", cooldown: 60,
    recipe: { parts: [blip(660, 990, 0, 0.07, 0.11)] } },
  { id: "ui.toggle_off", label: "Toggle off", category: "interaction", bus: "ui", tier: "essential", cooldown: 60,
    recipe: { parts: [blip(990, 660, 0, 0.07, 0.1)] } },
  { id: "ui.hover", label: "Hover", category: "interaction", bus: "ui", tier: "rich", cooldown: 90,
    recipe: { parts: [{ f: 2200, a: 0.002, d: 0.025, g: 0.025 }] } },
  // ---------------------------------------------------------------- intelligence
  { id: "intel.activate", label: "AURA activation", category: "intelligence", bus: "ui", tier: "essential", important: true, cooldown: 4000,
    recipe: { parts: [whoosh(1200, 3000, 0, 0.5, 0.07, 0.25), { f: N.D3, a: 0.2, d: 1.0, g: 0.09 },
      ...bell(N.D5, 0.05, 0.11, 1.0, -0.15), ...bell(N.A5, 0.17, 0.1, 1.0, 0.15), ...bell(N.E6, 0.29, 0.09, 1.1)], reverb: 0.55 } },
  { id: "intel.listen_start", label: "Listening starts", category: "intelligence", bus: "ui", tier: "essential", cooldown: 200,
    recipe: { parts: [blip(620, 1240, 0, 0.12, 0.13), ...bell(N.D6, 0.05, 0.04, 0.2)], reverb: 0.15 } },
  { id: "intel.listen_stop", label: "Listening stops", category: "intelligence", bus: "ui", tier: "essential", cooldown: 200,
    recipe: { parts: [blip(1240, 620, 0, 0.12, 0.11)], reverb: 0.1 } },
  { id: "intel.thinking", label: "Thinking", category: "intelligence", bus: "ui", tier: "standard", cooldown: 4000,
    recipe: { parts: [{ f: N.E6, a: 0.01, d: 0.12, g: 0.028 }, { f: N.A6, at: 0.07, a: 0.01, d: 0.12, g: 0.024, pan: 0.3 },
      { f: N.Fs6, at: 0.14, a: 0.01, d: 0.16, g: 0.022, pan: -0.3 }], reverb: 0.4 } },
  { id: "intel.planning", label: "Planning", category: "intelligence", bus: "ui", tier: "standard", cooldown: 3000,
    recipe: { parts: [{ wave: "triangle", f: N.D5, a: 0.02, d: 0.25, g: 0.06 }, { wave: "triangle", f: N.A5, at: 0.12, a: 0.02, d: 0.3, g: 0.06 }], reverb: 0.35 } },
  { id: "intel.agent_activate", label: "Agent activation", category: "intelligence", bus: "ui", tier: "standard", cooldown: 400,
    recipe: { parts: [{ f: N.A6, a: 0.003, d: 0.3, g: 0.055, fm: { ratio: 3.01, index: 1 } }], reverb: 0.3 } },
  { id: "intel.agent_handoff", label: "Agent handoff", category: "intelligence", bus: "ui", tier: "standard", cooldown: 400,
    recipe: { parts: [{ f: N.E6, a: 0.003, d: 0.22, g: 0.045, pan: -0.5, fm: { ratio: 3.01, index: 1 } },
      { f: N.A6, at: 0.09, a: 0.003, d: 0.26, g: 0.045, pan: 0.5, fm: { ratio: 3.01, index: 1 } }], reverb: 0.3 } },
  { id: "intel.task_complete", label: "Task complete", category: "intelligence", bus: "ui", tier: "standard", cooldown: 300,
    recipe: { parts: [...bell(N.Fs5, 0, 0.1, 0.5)], reverb: 0.3 } },
  // ---------------------------------------------------------------- mission
  { id: "mission.created", label: "Mission created", category: "mission", bus: "notification", tier: "standard", cooldown: 500,
    recipe: { parts: [whoosh(600, 2000, 0, 0.2, 0.06, 0.04), ...bell(N.D5, 0.02, 0.08, 0.5), ...bell(N.A5, 0.1, 0.07, 0.6)], reverb: 0.35 } },
  { id: "mission.started", label: "Mission started", category: "mission", bus: "notification", tier: "standard", cooldown: 500,
    recipe: { parts: [{ f: N.D4, to: N.D5, a: 0.04, d: 0.25, g: 0.07 }, ...bell(N.A5, 0.18, 0.07, 0.5)], reverb: 0.35 } },
  { id: "mission.checkpoint", label: "Checkpoint reached", category: "mission", bus: "notification", tier: "standard", cooldown: 700,
    recipe: { parts: [...bell(N.E6, 0, 0.05, 0.35), tick(0, 0.03)], reverb: 0.25 } },
  { id: "mission.approval_required", label: "Approval required", category: "mission", bus: "notification", tier: "essential", important: true, cooldown: 2500,
    recipe: { parts: [...bell(N.E6, 0, 0.12, 0.45, 0, 1.5), ...bell(N.A5, 0.16, 0.12, 0.55, 0, 1.5),
      ...bell(N.E6, 0.52, 0.06, 0.4, 0, 1.5), ...bell(N.A5, 0.68, 0.06, 0.6, 0, 1.5)], reverb: 0.35 } },
  { id: "mission.approval_granted", label: "Approval granted", category: "mission", bus: "notification", tier: "essential", cooldown: 600,
    recipe: { parts: [...bell(N.A5, 0, 0.1, 0.35), ...bell(N.D6, 0.07, 0.11, 0.6)], reverb: 0.3 } },
  { id: "mission.completed", label: "Mission completed", category: "mission", bus: "notification", tier: "essential", important: true, cooldown: 1500,
    recipe: { parts: [{ f: N.D3, a: 0.05, d: 1.2, g: 0.09 }, ...bell(N.D5, 0, 0.1, 1.1, -0.2), ...bell(N.Fs5, 0.09, 0.09, 1.1, 0.2),
      ...bell(N.A5, 0.18, 0.09, 1.1, -0.1), ...bell(N.D6, 0.3, 0.1, 1.3, 0.1)], reverb: 0.6 } },
  { id: "mission.failed", label: "Mission failed", category: "mission", bus: "notification", tier: "essential", important: true, cooldown: 1500,
    recipe: { parts: [{ wave: "triangle", f: N.A4, a: 0.01, d: 0.4, g: 0.11 }, { wave: "triangle", f: N.F4, at: 0.18, a: 0.01, d: 0.4, g: 0.11 },
      { wave: "triangle", f: N.D4, at: 0.36, a: 0.01, d: 0.6, g: 0.11 }], reverb: 0.3, lowpass: 1800 } },
  // ---------------------------------------------------------------- voice
  { id: "voice.wake", label: "Wake word detected", category: "voice", bus: "voice", tier: "essential", important: true, cooldown: 1200,
    recipe: { parts: [...bell(N.D6, 0, 0.1, 0.7, -0.1, 3.0), ...bell(N.A6, 0, 0.06, 0.6, 0.1, 3.0), ...bell(N.E6, 0.1, 0.09, 0.7),
      { kind: "noise", filter: "highpass", f: 6000, a: 0.005, d: 0.15, g: 0.03 }], reverb: 0.35 } },
  { id: "voice.rec_start", label: "Recording started", category: "voice", bus: "voice", tier: "essential", cooldown: 200,
    recipe: { parts: [blip(620, 1240, 0, 0.12, 0.13), ...bell(N.D6, 0.05, 0.04, 0.2)], reverb: 0.15 } },
  { id: "voice.rec_stop", label: "Recording stopped", category: "voice", bus: "voice", tier: "essential", cooldown: 200,
    recipe: { parts: [blip(1240, 620, 0, 0.12, 0.11), tick(0.1, 0.03)], reverb: 0.1 } },
  { id: "voice.stt_done", label: "Speech recognised", category: "voice", bus: "voice", tier: "standard", cooldown: 300,
    recipe: { parts: [{ f: N.A6, a: 0.002, d: 0.05, g: 0.045 }, { f: N.A6, at: 0.07, a: 0.002, d: 0.07, g: 0.04 }] } },
  { id: "voice.speak_start", label: "AURA starts speaking", category: "voice", bus: "voice", tier: "standard", cooldown: 500,
    recipe: { parts: [{ kind: "noise", filter: "bandpass", f: 800, to: 1400, a: 0.05, d: 0.2, g: 0.05 }, { f: N.A4, a: 0.03, d: 0.3, g: 0.05 }], reverb: 0.25 } },
  // ---------------------------------------------------------------- notifications
  { id: "notify.alert", label: "Important alert", category: "notification", bus: "notification", tier: "essential", important: true, cooldown: 2000,
    recipe: { parts: [...bell(N.E6, 0, 0.14, 0.4), ...bell(N.A6, 0.12, 0.13, 0.4), ...bell(N.E6, 0.24, 0.12, 0.6)], reverb: 0.3 } },
  { id: "notify.background_done", label: "Background task done", category: "notification", bus: "notification", tier: "essential", important: true, cooldown: 1500,
    recipe: { parts: [...bell(N.D5, 0, 0.1, 0.5), ...bell(N.Fs5, 0.12, 0.1, 0.7)], reverb: 0.35 } },
  { id: "notify.approval", label: "Approval request", category: "notification", bus: "notification", tier: "essential", important: true, cooldown: 2500,
    recipe: { parts: [...bell(N.E6, 0, 0.1, 0.45, 0, 1.5), ...bell(N.A5, 0.16, 0.1, 0.6, 0, 1.5)], reverb: 0.35 } },
  { id: "notify.warning", label: "Warning", category: "notification", bus: "notification", tier: "essential", cooldown: 1500,
    recipe: { parts: [{ wave: "triangle", f: N.E5, a: 0.01, d: 0.25, g: 0.1 }, { wave: "triangle", f: N.Cs5, at: 0.15, a: 0.01, d: 0.35, g: 0.1 }], reverb: 0.2 } },
  { id: "notify.error", label: "Error", category: "notification", bus: "notification", tier: "essential", important: true, cooldown: 1500,
    recipe: { parts: [{ wave: "square", f: N.Bb3, a: 0.005, d: 0.22, g: 0.07 }, { wave: "square", f: N.A3, at: 0.14, a: 0.005, d: 0.32, g: 0.07 }], lowpass: 1400, reverb: 0.15 } },
];

export const SOUNDS: Record<AuraEventId, SoundDef> = Object.fromEntries(defs.map((d) => [d.id, d])) as Record<AuraEventId, SoundDef>;

/** Played at unlock so the first click, transition or voice cue has no render delay. */
export const PRELOAD: AuraEventId[] = ["ui.confirm", "ui.select", "ui.toggle_on", "ui.toggle_off", "nav.transition", "panel.open",
  "panel.close", "intel.activate", "voice.rec_start", "voice.rec_stop", "voice.wake", "mission.approval_required", "mission.completed"];
