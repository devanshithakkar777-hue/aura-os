export type CoreState = "idle" | "listening" | "thinking" | "executing" | "speaking" | "error";
export type Dashboard = "command" | "research" | "coding" | "personal";

export interface Agent {
  id: string;
  name: string;
  category: string;
  description: string;
  keywords: string[];
  capabilities: string[];
  allowed_tools: string[];
  memory_namespace: string;
  activity_count: number;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  agent_id: string | null;
  provider: string | null;
  model: string | null;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface Task {
  id: string;
  title: string;
  notes: string;
  status: "todo" | "in_progress" | "done";
  priority: "low" | "medium" | "high";
  agent_id: string | null;
  conversation_id: string | null;
  due_date: string | null;
  created_at: string;
}

export interface Approval {
  id: string;
  agent_id: string;
  action_type: string;
  tool: string;
  summary: string;
  arguments: Record<string, unknown>;
  risk: "low" | "medium" | "high";
  status: "pending" | "approved" | "rejected" | "cancelled" | "expired";
  conversation_id: string | null;
  decision_note: string;
  created_at: string;
  expires_at: string;
}

export interface Activity {
  id: string;
  kind: string;
  agent_id: string | null;
  summary: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface Route {
  primary: string;
  supporting: string[];
  scores: Record<string, number>;
  reason: string;
}

export interface TurnResult {
  conversation_id: string;
  user_message: Message;
  assistant_message: Message;
  route: Route;
  tasks_created: Task[];
  approvals_requested: Approval[];
  approval_decision: Approval | null;
  blocked: string[];
  speak_text: string;
  language: string;
}

export interface ConverseResult {
  transcript: { text: string; language: string; probability: number; duration: number };
  result: TurnResult | null;
  tts_available?: boolean;
}

export interface Health {
  status: string;
  version: string;
  agents: number;
  model: string;
  stats: { conversations: number; messages: number; open_tasks: number; pending_approvals: number };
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
