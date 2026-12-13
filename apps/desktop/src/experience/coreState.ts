import type { CoreState, Mission } from "../lib/types";

/**
 * Visual states of the AURA Core. Every one is derived from real application state
 * (voice pipeline, chat requests, missions, approvals, emergency stop); nothing here is decorative.
 */
export type VisualState =
  | "idle" | "listening" | "thinking" | "planning" | "executing"
  | "awaiting_approval" | "speaking" | "completed" | "error";

export const VISUAL_STATES: VisualState[] = [
  "idle", "listening", "thinking", "planning", "executing", "awaiting_approval", "speaking", "completed", "error",
];

export interface StateLook {
  label: string;          // short label for the command bar
  announce: string;       // sentence for screen readers
  color: string;          // primary hue
  color2: string;         // secondary hue mixed into the shell
  amp: number;            // surface displacement
  spin: number;           // rotation speed (rad/s)
  noiseSpeed: number;     // how fast the surface flows
  ringSpeed: number;      // pedestal ring speed
  particles: number;      // particle swirl speed
  flicker: number;        // 0..1, only for error and never in reduced motion
}

// Palette: idle cyan, thinking violet, approval pink, executing amber, completed green, error orange.
export const STATE_LOOK: Record<VisualState, StateLook> = {
  idle:              { label: "Ready",              announce: "AURA is ready.",                          color: "#4cc9ff", color2: "#8b3dff", amp: 0.07, spin: 0.15, noiseSpeed: 0.35, ringSpeed: 0.15, particles: 0.12, flicker: 0 },
  listening:         { label: "Listening",          announce: "AURA is listening.",                      color: "#3dffd0", color2: "#38cfff", amp: 0.12, spin: 0.35, noiseSpeed: 0.6,  ringSpeed: 0.5,  particles: 0.3,  flicker: 0 },
  thinking:          { label: "Thinking",           announce: "AURA is thinking.",                       color: "#a77bff", color2: "#4f7dff", amp: 0.16, spin: 0.9,  noiseSpeed: 0.9,  ringSpeed: 1.2,  particles: 1.4,  flicker: 0 },
  planning:          { label: "Planning",           announce: "AURA is planning a mission.",             color: "#7c9cff", color2: "#a77bff", amp: 0.11, spin: 0.5,  noiseSpeed: 0.55, ringSpeed: 0.8,  particles: 0.7,  flicker: 0 },
  executing:         { label: "Executing",          announce: "AURA is working on a mission.",           color: "#ffc857", color2: "#ff7ad9", amp: 0.14, spin: 0.6,  noiseSpeed: 0.75, ringSpeed: 0.8,  particles: 0.9,  flicker: 0 },
  awaiting_approval: { label: "Awaiting approval",  announce: "AURA is waiting for your approval.",      color: "#e25cff", color2: "#8b5cf6", amp: 0.06, spin: 0.08, noiseSpeed: 0.25, ringSpeed: 0.1,  particles: 0.08, flicker: 0 },
  speaking:          { label: "Speaking",           announce: "AURA is speaking.",                       color: "#6aa8ff", color2: "#38cfff", amp: 0.1,  spin: 0.3,  noiseSpeed: 0.5,  ringSpeed: 0.4,  particles: 0.3,  flicker: 0 },
  completed:         { label: "Completed",          announce: "Mission completed.",                      color: "#34d399", color2: "#4cc9ff", amp: 0.09, spin: 0.25, noiseSpeed: 0.4,  ringSpeed: 0.6,  particles: 0.5,  flicker: 0 },
  error:             { label: "Attention",          announce: "Something needs your attention.",         color: "#ff7a45", color2: "#b4235a", amp: 0.2,  spin: 0.05, noiseSpeed: 0.3,  ringSpeed: 0.05, particles: 0.05, flicker: 0.35 },
};

export interface CoreInputs {
  raw: CoreState;                 // interaction state from the store (voice + chat)
  halted: boolean;                // emergency stop
  online: boolean;
  pendingApprovals: number;
  missions: Pick<Mission, "status">[];
  transient: "completed" | "error" | null;  // short-lived outcome flashes from real events
}

/**
 * Priority, highest first. What you are doing right now (talking, listening) beats background work;
 * anything that needs you beats work AURA can finish on its own.
 */
export function deriveVisualState(i: CoreInputs): VisualState {
  if (i.raw === "error" || i.halted) return "error";
  if (i.raw === "listening") return "listening";
  if (i.raw === "speaking") return "speaking";
  if (i.raw === "thinking") return "thinking";
  if (i.transient === "error") return "error";
  if (i.pendingApprovals > 0 || i.missions.some((m) => m.status === "awaiting_approval")) return "awaiting_approval";
  if (i.missions.some((m) => m.status === "planning")) return "planning";
  if (i.raw === "executing" || i.missions.some((m) => m.status === "running")) return "executing";
  if (i.transient === "completed") return "completed";
  return "idle";
}
