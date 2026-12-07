import type {
  Activity, Agent, Approval, ComponentsHealth, Mission, MissionEvent, MissionKind, Overview, Conversation, Memory, Metrics, Policy, Profile, Recommendation, Tool, ConverseResult, Health, Message, ModelStatus, Task, TurnResult, VoiceStatus,
} from "./types";

export const API_BASE: string = (import.meta.env.VITE_AURA_API as string | undefined) ?? "http://127.0.0.1:8765";
/** Versioned API contract (backend mounts every route under /api/v1). */
export const API_ROOT = `${API_BASE}/api/v1`;
export const WS_ROOT = API_ROOT.replace(/^http/, "ws");

let tokenPromise: Promise<string> | null = null;

/** Per-launch API token from the desktop shell (empty in browser/dev mode, where the backend is open). */
export function apiToken(): Promise<string> {
  if (!tokenPromise) {
    tokenPromise = "__TAURI_INTERNALS__" in window
      ? import("@tauri-apps/api/core").then(({ invoke }) => invoke<string>("backend_token")).catch(() => "")
      : Promise.resolve("");
  }
  return tokenPromise;
}

async function authHeaders(): Promise<Record<string, string>> {
  const t = await apiToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

/** Error carrying the backend's structured envelope ({error: {code, message, request_id}}). */
export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string, public requestId?: string) {
    super(message);
  }
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const e = body.error ?? {};
    return new ApiError(e.message ?? body.detail ?? res.statusText, res.status, e.code, e.request_id);
  } catch {
    return new ApiError(res.statusText || `HTTP ${res.status}`, res.status);
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_ROOT + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(await authHeaders()), ...(init?.headers ?? {}) },
  });
  if (!res.ok) throw await toError(res);
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<Health>("/health"),
  components: () => req<ComponentsHealth>("/health/components"),
  agents: () => req<Agent[]>("/agents"),
  models: () => req<ModelStatus>("/models/status"),
  chat: (message: string, conversation_id?: string | null, agent_id?: string | null) =>
    req<TurnResult>("/chat", { method: "POST", body: JSON.stringify({ message, conversation_id, agent_id }) }),
  conversations: () => req<Conversation[]>("/conversations"),
  messages: (id: string) => req<Message[]>(`/conversations/${id}/messages`),
  deleteConversation: (id: string) => req<{ ok: boolean }>(`/conversations/${id}`, { method: "DELETE" }),
  tasks: () => req<Task[]>("/tasks"),
  createTask: (title: string, priority: Task["priority"] = "medium") =>
    req<Task>("/tasks", { method: "POST", body: JSON.stringify({ title, priority }) }),
  updateTask: (id: string, patch: Partial<Task>) =>
    req<Task>(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteTask: (id: string) => req<{ ok: boolean }>(`/tasks/${id}`, { method: "DELETE" }),
  approvals: (status?: string) => req<Approval[]>(`/approvals${status ? `?status=${status}` : ""}`),
  approve: (id: string) => req<Approval>(`/approvals/${id}/approve`, { method: "POST" }),
  reject: (id: string, reason = "") =>
    req<Approval>(`/approvals/${id}/reject`, { method: "POST", body: JSON.stringify({ reason }) }),
  editApproval: (id: string, summary: string) =>
    req<Approval>(`/approvals/${id}`, { method: "PATCH", body: JSON.stringify({ summary }) }),
  activity: (limit = 60) => req<Activity[]>(`/activity?limit=${limit}`),
  system: () => req<{ halted: boolean; data_dir: string; version: string }>("/system"),
  emergencyStop: () => req<{ halted: boolean; cancelled: number; missions_paused: number }>("/system/emergency-stop", { method: "POST" }),
  profile: () => req<{ profile_id: string; profile_dir: string; entitlements: { edition: string; note: string };
    secrets: { backend: string; configured: Record<string, boolean> } }>("/system/profile"),
  setSecret: (name: string, value: string) =>
    req<{ backend: string; configured: Record<string, boolean> }>("/system/secrets", { method: "POST", body: JSON.stringify({ name, value }) }),
  getProfile: () => req<Profile>("/profile"),
  saveProfile: (p: Profile) => req<Profile>("/profile", { method: "PUT", body: JSON.stringify(p) }),
  resetProfile: () => req<Profile>("/profile/reset", { method: "POST" }),
  recommendation: () => req<Recommendation>("/profile/recommendation"),
  metrics: () => req<Metrics>("/system/metrics"),
  memories: (q = "", includeExpired = false) =>
    req<Memory[]>(`/memories?include_expired=${includeExpired}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  addMemory: (content: string, expires_at?: string | null) =>
    req<Memory>("/memories", { method: "POST", body: JSON.stringify({ content, expires_at }) }),
  editMemory: (id: string, patch: { content?: string; expires_at?: string }) =>
    req<Memory>(`/memories/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteMemory: (id: string) => req<{ ok: boolean }>(`/memories/${id}`, { method: "DELETE" }),
  search: (q: string) => req<Message[]>(`/search?q=${encodeURIComponent(q)}`),
  audit: (kind = "", limit = 200) => req<Activity[]>(`/activity?limit=${limit}${kind ? `&kind=${encodeURIComponent(kind)}` : ""}`),
  allApprovals: () => req<Approval[]>("/approvals"),
  policies: () => req<Policy[]>("/approvals/policies"),
  tools: () => req<Tool[]>("/tools"),
  resume: () => req<{ halted: boolean }>("/system/resume", { method: "POST" }),
  voiceStatus: () => req<VoiceStatus>("/voice/status"),
  folders: () => req<{ folders: string[]; documents_dir: string }>("/system/folders"),
  setFolders: (folders: string[]) => req<{ folders: string[]; documents_dir: string }>("/system/folders", { method: "PUT", body: JSON.stringify({ folders }) }),
  overview: (today: string) => req<Overview>(`/overview?today=${today}`),
  missions: (status?: string) => req<Mission[]>(`/missions${status ? `?status=${status}` : ""}`),
  mission: (id: string) => req<Mission>(`/missions/${id}`),
  missionEvents: (id: string) => req<MissionEvent[]>(`/missions/${id}/events`),
  createMission: (objective: string, kind: MissionKind, require_checkpoint_approval: boolean) =>
    req<Mission>("/missions", { method: "POST", body: JSON.stringify({ objective, kind, require_checkpoint_approval }) }),
  cancelMission: (id: string) => req<Mission>(`/missions/${id}/cancel`, { method: "POST" }),
  retryMission: (id: string) => req<Mission>(`/missions/${id}/retry`, { method: "POST" }),
  missionFile: async (id: string, name: string): Promise<string> => {
    const res = await fetch(`${API_ROOT}/missions/${id}/files/${encodeURIComponent(name)}`, { headers: await authHeaders() });
    if (!res.ok) throw await toError(res);
    return res.text();
  },
  converse: async (wav: Blob, conversation_id?: string | null): Promise<ConverseResult> => {
    const q = conversation_id ? `?conversation_id=${encodeURIComponent(conversation_id)}` : "";
    const res = await fetch(`${API_ROOT}/voice/converse${q}`, {
      method: "POST", body: wav, headers: { "Content-Type": "audio/wav", ...(await authHeaders()) },
    });
    if (!res.ok) throw await toError(res);
    return res.json();
  },
  /** Returns WAV audio from Piper, or null when the desktop should use a Windows system voice. */
  speak: async (text: string, language: string): Promise<ArrayBuffer | null> => {
    const res = await fetch(`${API_ROOT}/voice/speak`, {
      method: "POST", body: JSON.stringify({ text, language }),
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    });
    if (res.status === 204 || !res.ok) return null;
    return res.arrayBuffer();
  },
};
