/**
 * Environment Registry: one entry per screen. Each environment owns its scene module, camera
 * preset, accent, ambient soundscape and navigation sound variant. "core" (phase 2), "operations"
 * and "intelligence" (phase 3), "knowledge" and "digital-env" (phase 4), "forge" and "simulation" (phase 5) and the seven phase 6 environments are built; the rest are listed with the phase that builds them (see docs/UX_IMPLEMENTATION_ROADMAP.md),
 * and use the shared backdrop (frozen, no render loop) until then.
 */
import type { Screen } from "../../lib/types";
import type { AmbientDef } from "../audio/ambient";

export type EnvStatus = "built" | "planned";

export interface EnvironmentDef {
  id: string;
  screen: Screen;
  name: string;        // the environment's name in the AURA universe
  status: EnvStatus;
  phase: number;       // roadmap phase that builds it
  accent: string;
  ambient: AmbientDef;
  /** Pitch offset for the navigation whoosh when entering, in cents, so each place sounds distinct. */
  navDetune: number;
}

const D2 = 73.42;
const SHIMMER = [587.33, 739.99, 880, 1174.66, 1318.51];

export const ENVIRONMENTS: Record<Screen, EnvironmentDef> = {
  command:     { id: "core",         screen: "command",     name: "The Core",                 status: "built",   phase: 2, accent: "#4cc9ff", navDetune: 0,    ambient: { root: D2, cutoff: 340, shimmer: SHIMMER, level: 1 } },
  missions:    { id: "operations",   screen: "missions",    name: "Operations Universe",      status: "built",   phase: 3, accent: "#ffc857", navDetune: 200,  ambient: { root: 55, cutoff: 300, shimmer: [440, 659.25, 880, 1318.51], level: 0.8 } },
  agents:      { id: "intelligence", screen: "agents",      name: "Intelligence Lab",         status: "built",   phase: 3, accent: "#a77bff", navDetune: 400,  ambient: { root: 82.41, cutoff: 420, shimmer: [659.25, 830.61, 987.77, 1318.51], level: 0.8 } },
  tasks:       { id: "tasks",        screen: "tasks",       name: "Task Deck",                status: "built",   phase: 6, accent: "#38cfff", navDetune: 100,  ambient: { root: 73.42, cutoff: 300, shimmer: [587.33, 880], level: 0.55 } },
  world:       { id: "knowledge",    screen: "world",       name: "Knowledge Universe",       status: "built",   phase: 4, accent: "#7c9cff", navDetune: -300, ambient: { root: 61.74, cutoff: 260, shimmer: [493.88, 739.99, 987.77, 1479.98], level: 0.8 } },
  workspaces:  { id: "digital-env",  screen: "workspaces",  name: "Digital Environment",      status: "built",   phase: 4, accent: "#56f0c3", navDetune: -100, ambient: { root: 98, cutoff: 520, shimmer: [783.99, 1174.66, 1567.98], level: 0.7 } },
  skills:      { id: "forge",        screen: "skills",      name: "Creation Chamber",         status: "built",   phase: 5, accent: "#ff9b6b", navDetune: 300,  ambient: { root: 65.41, cutoff: 380, shimmer: [523.25, 783.99, 1046.5], level: 0.75 } },
  simulation:  { id: "simulation",   screen: "simulation",  name: "Simulation Chamber",       status: "built",   phase: 5, accent: "#5ee7ff", navDetune: 500,  ambient: { root: 87.31, cutoff: 600, shimmer: [698.46, 880, 1318.51, 1760], level: 0.65 } },
  evolution:   { id: "dream",        screen: "evolution",   name: "Dream Observatory",        status: "built",   phase: 6, accent: "#e25cff", navDetune: -500, ambient: { root: 46.25, cutoff: 260, shimmer: [739.99, 1108.73, 1479.98, 1864.66], level: 0.7 } },
  memory:      { id: "archive",      screen: "memory",      name: "Memory Archive",           status: "built",   phase: 6, accent: "#c69bff", navDetune: -200, ambient: { root: 58.27, cutoff: 240, shimmer: [466.16, 698.46, 932.33], level: 0.6 } },
  integrations:{ id: "hub",          screen: "integrations",name: "Connection Hub",           status: "built",   phase: 6, accent: "#6bd0ff", navDetune: 150,  ambient: { root: 69.3, cutoff: 360, shimmer: [554.37, 830.61, 1108.73], level: 0.55 } },
  security:    { id: "vault",        screen: "security",    name: "Control Vault",            status: "built",   phase: 6, accent: "#34d399", navDetune: -400, ambient: { root: 51.91, cutoff: 200, shimmer: [], level: 0.55 } },
  system:      { id: "engine-room",  screen: "system",      name: "Engine Room",              status: "built",   phase: 6, accent: "#9dff6b", navDetune: -600, ambient: { root: 49, cutoff: 180, shimmer: [], level: 0.6 } },
  profile:     { id: "identity",     screen: "profile",     name: "Identity",                 status: "built",   phase: 6, accent: "#ff9bb5", navDetune: 250,  ambient: { root: 77.78, cutoff: 320, shimmer: [622.25, 932.33, 1244.51], level: 0.55 } },
};

export function environmentFor(screen: Screen): EnvironmentDef { return ENVIRONMENTS[screen] ?? ENVIRONMENTS.command; }
