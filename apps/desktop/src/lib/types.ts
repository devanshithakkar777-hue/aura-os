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
