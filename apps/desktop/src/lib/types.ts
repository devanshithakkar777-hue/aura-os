export type CoreState = "idle" | "listening" | "thinking" | "executing" | "speaking" | "error";
export type Dashboard = "command" | "research" | "coding" | "personal";

import type { components } from "./contracts.gen";

type S = components["schemas"];
// Generated from the backend's Pydantic contracts (python scripts/export_contracts.py).
export type Agent = S["AgentOut"];
export type Message = S["MessageOut"];
export type Conversation = S["ConversationOut"];
export type Task = S["TaskOut"];
export type Approval = S["ApprovalOut"];
export type Activity = S["ActivityOut"];
export type Route = S["RouteDecision"];
export type TurnResult = S["TurnResult"];
export type Health = S["HealthOut"];
export type ComponentsHealth = S["ComponentsHealthOut"];
export type Memory = S["MemoryOut"];
export type Profile = S["PersonalProfile"];
export type Mission = S["MissionOut"];
export type MissionStep = S["StepOut"];
export type MissionEvent = S["EventOut"];
export type Overview = S["OverviewOut"];
export type Insight = S["Insight"];
export type WorldNode = S["WorldNode"];
export type MissionKind = Mission["kind"];
export type Screen = "command" | "missions" | "agents" | "tasks" | "memory" | "security" | "system" | "integrations" | "profile"
  | "workspaces" | "skills" | "world" | "simulation" | "evolution";
export type WorkspaceT = S["WorkspaceOut"];
export type Skill = S["SkillOut"];
export type Entity = S["EntityOut"];
export type Relation = S["RelationOut"];
export type WorldGraph = S["WorldGraphOut"];
export type Suggestion = S["SuggestionOut"];

export interface SimStep { idx: number; title: string; kind: string; agent_id: string; agent: string; tool: string | null;
  arguments: Record<string, unknown>; decision: string | null; reason: string; risk: string }
export interface Simulation {
  objective: string; kind: MissionKind; plan: Record<string, unknown> & { title: string; planner: string; assumptions: string[] };
  steps: SimStep[]; approvals_needed: number; estimated_model_calls: number;
  estimate: { samples: number; median_seconds: number | null; median_model_calls: number | null; past_success_rate: number | null };
  risks: string[]; acceptance: { id: string; description: string }[]; side_effects: string;
}
export interface EvolutionWeek { week: string; missions_completed: number; missions_ended: number; success_rate: number | null;
  tasks_created: number; tasks_done: number; approvals: number; tool_runs: number; conversations: number }
export interface Evolution { weeks: EvolutionWeek[]; agents: { agent_id: string; n: number }[];
  skills: { name: string; runs: number; successes: number }[] }
export interface CustomAgentIn { name: string; description: string; keywords: string[]; capabilities: string[];
  allowed_tools: string[]; instructions: string }
export interface Why { memory: string[]; world: string[]; workspace: string | null; profile_used: boolean; tone: string;
  route_reason: string; agent: string; provider: string; model: string }

export interface Gpu { name: string; vram_total_mb: number | null; vram_used_mb: number | null; utilization_pct: number | null; temperature_c: number | null }
export interface Metrics {
  hardware: { os: string; machine: string; cpu: string; cpu_cores: number; cpu_threads: number; ram_total_gb: number };
  cpu_pct: number; ram_used_gb: number; ram_pct: number; disk_free_gb: number; disk_total_gb: number;
  backend_rss_mb: number; gpus: Gpu[];
}
export interface Recommendation {
  hardware: Metrics["hardware"]; gpus: Gpu[]; disk_free_gb: number;
  recommended: { model: string; size_gb: number; reason: string }; installed_models: string[]; command: string;
}
export interface Policy { tool: string; label: string; permission: string; risk: string }
export interface Tool { name: string; description: string; implemented: boolean; label: string; permission: string; risk: string }

export interface ConverseResult {
  transcript: { text: string; language: string; probability: number; duration: number };
  result: TurnResult | null;
  tts_available?: boolean;
}

export interface ModelStatus {
  mode: string;
  active: string;
  ollama: { host: string; model: string; reachable: boolean; model_installed: boolean; models: string[] };
  anthropic: { configured: boolean; model: string };
  openai: { configured: boolean; model: string };
}

export interface VoiceStatus {
  enabled: boolean;
  push_to_talk: boolean;
  wake_word: boolean;
  stt: { installed: boolean; model: string; loaded: boolean; device: string | null; languages: string[]; error: string | null };
  tts: { installed: boolean; voices: Record<string, { voice: string | null; ready: boolean }>; voices_dir: string };
  wake: { phrase: string; installed: boolean; model_path: string; model_present: boolean; ready: boolean; reason: string | null };
  persona: { voice: string; personality: string };
}

export interface Connector { id: "github" | "email" | "calendar"; label: string; connected: boolean; secret_stored: boolean;
  settings: { repos?: string[]; login?: string; address?: string; smtp_host?: string; smtp_port?: number; imap_host?: string;
    imap_port?: number; display_name?: string }; tools: string[]; note: string }

/** A skill built into AURA that you call from chat, e.g. "/prompt-master <your idea>". */
export interface BuiltinSkill {
  id: string;
  name: string;
  description: string;
  agent_id: string;
  usage: string;
}
