import type {
  Connector, CustomAgentIn, Entity, Evolution, Relation, Simulation, Skill, Suggestion, WorkspaceT, WorldGraph,
  Activity, Agent, Approval, ComponentsHealth, Mission, MissionEvent, MissionKind, Overview, Conversation, Memory, Metrics, Policy, Profile, Recommendation, Tool, ConverseResult, Health, Message, ModelStatus, Task, TurnResult, VoiceStatus,
} from "./types";

/** Browser/dev only: `?apiPort=8799` points the UI at a backend on another local port (test runs next to an
 * installed AURA on 8765). Loopback ports only; the desktop app always uses its own backend. */
function devPortOverride(): string | null {
  if (typeof window === "undefined" || "__TAURI_INTERNALS__" in window) return null;
  const q = new URLSearchParams(window.location.search).get("apiPort") ?? window.sessionStorage.getItem("aura.apiPort");
  if (!q || !/^\d{2,5}$/.test(q) || Number(q) > 65535) return null;
  window.sessionStorage.setItem("aura.apiPort", q);
  return `http://127.0.0.1:${q}`;
}

export const API_BASE: string = devPortOverride() ?? (import.meta.env.VITE_AURA_API as string | undefined) ?? "http://127.0.0.1:8765";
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

/** Files picked, dropped or from a folder (path = folder-relative path when a folder was chosen). */
export interface PickedFile { file: File; path: string }

export interface Attachment {
  id: string; conversation_id: string | null; upload_id: string; name: string; rel_path: string; mime: string;
  kind: string; size: number; status: "ready" | "unsupported" | "error" | "skipped"; detail: string; chars: number;
}
export interface UploadResult { upload_id: string; attachments: Attachment[]; summary: Record<string, number> }

async function upload(files: PickedFile[], conversationId?: string | null): Promise<UploadResult> {
  const form = new FormData();
  for (const f of files) form.append("files", f.file, f.path || f.file.name);
  const q = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : "";
  // no Content-Type header: the browser sets the multipart boundary itself
  const res = await fetch(`${API_ROOT}/attachments${q}`, { method: "POST", body: form, headers: await authHeaders() });
  if (!res.ok) throw await toError(res);
  return res.json() as Promise<UploadResult>;
}

export interface EvalMetric {
  history: { value: number; n: number; label: string; at: string }[];
  live?: { value: number; n: number }; latest: number | null; previous: number | null;
  trend: "better" | "worse" | "same" | null; higher_is_better?: boolean; error?: string;
}
export type EvalDashboard = Record<string, Record<string, EvalMetric>>;

export interface FocusStep { id: string; task_id: string; idx: number; title: string; minutes: number; done: boolean; source: string }
export interface NextAction {
  kind: "task" | "mission_approval" | "none"; id?: string; title: string; reason: string;
  first_step: { id?: string; title: string; minutes: number }; steps_left: number | null; due_date?: string | null;
}
export interface FocusSession { id: string; task_id: string | null; step_id: string | null; title: string; minutes: number;
  started_at: string; ends_at: string; remaining_seconds: number; over: boolean }

export interface DailyBrief { date: string; greeting: string; top_three: NextAction[]; due_this_week: { title: string; due_date: string }[];
  overdue: number; approvals_waiting: number; missions_running: string[]; missions_finished: { title: string; status: string }[]; note: string }

/** Samarthya domain (education, career, growth) under /api/v1/samarthya. */
export async function samarthyaFile(path: string): Promise<Blob> {
  const res = await fetch(`${API_ROOT}/samarthya${path}`, { headers: await authHeaders() });
  if (!res.ok) throw await toError(res);
  return res.blob();
}

export const api = {
  samarthya: <T = Record<string, unknown>>(path: string, method = "GET", body?: unknown) =>
    req<T>(`/samarthya${path}`, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) }),
  brief: () => req<DailyBrief>("/brief/today"),
  focusNow: (skip: string[] = [], energy = "normal") =>
    req<NextAction>(`/focus/now?energy=${energy}${skip.map((s) => `&skip=${encodeURIComponent(s)}`).join("")}`),
  snoozeTask: (id: string, hours = 3) => req<{ until: string; message: string }>(`/tasks/${id}/snooze`, { method: "POST", body: JSON.stringify({ hours }) }),
  taskSteps: (id: string) => req<FocusStep[]>(`/tasks/${id}/steps`),
  breakdown: (id: string, replace = false) => req<FocusStep[]>(`/tasks/${id}/breakdown`, { method: "POST", body: JSON.stringify({ replace }) }),
  stepDone: (id: string) => req<{ next: FocusStep | null; all_done: boolean; message: string; done: number; total: number }>(`/focus/steps/${id}/done`, { method: "POST" }),
  focusCurrent: () => req<FocusSession | null>("/focus/current"),
  focusStart: (minutes: number, task_id?: string, step_id?: string) =>
    req<FocusSession>("/focus/start", { method: "POST", body: JSON.stringify({ minutes, task_id, step_id }) }),
  focusEnd: (id: string, outcome: "done" | "more_time" | "smaller" | "stopped") =>
    req<{ message: string; steps?: FocusStep[] }>(`/focus/${id}/end`, { method: "POST", body: JSON.stringify({ outcome }) }),
  evalDashboard: () => req<EvalDashboard>("/evals/dashboard"),
  uploadFiles: upload,
  deleteAttachment: (id: string) => req<{ ok: boolean }>(`/attachments/${id}`, { method: "DELETE" }),
  conversationAttachments: (id: string) => req<Attachment[]>(`/conversations/${id}/attachments`),
  health: () => req<Health>("/health"),
  components: () => req<ComponentsHealth>("/health/components"),
  agents: () => req<Agent[]>("/agents"),
  models: () => req<ModelStatus>("/models/status"),
  chat: (message: string, conversation_id?: string | null, agent_id?: string | null, attachment_ids: string[] = []) =>
    req<TurnResult>("/chat", { method: "POST", body: JSON.stringify({ message, conversation_id, agent_id, attachment_ids }) }),
  /** Streaming chat (server-sent events): onStart(streamId), onDelta(text); resolves with the full turn. */
  chatStream: async (message: string, conversation_id: string | null | undefined, agent_id: string | null | undefined,
    attachment_ids: string[], onStart: (sid: string) => void, onDelta: (t: string) => void): Promise<TurnResult> => {
    const res = await fetch(`${API_ROOT}/chat/stream`, {
      method: "POST", body: JSON.stringify({ message, conversation_id, agent_id, attachment_ids }),
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
    });
    if (!res.ok || !res.body) throw await toError(res);
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i: number;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const line = buf.slice(0, i).trim();
        buf = buf.slice(i + 2);
        if (!line.startsWith("data: ")) continue;
        const ev = JSON.parse(line.slice(6));
        if (ev.type === "start") onStart(ev.stream_id);
        else if (ev.type === "delta") onDelta(ev.text);
        else if (ev.type === "done") return ev.result as TurnResult;
        else if (ev.type === "error") throw new ApiError(ev.message, 500);
      }
    }
    throw new ApiError("The reply stream ended early", 500);
  },
  stopStream: (sid: string) => req<{ ok: boolean }>(`/chat/stream/${sid}/stop`, { method: "POST" }),
  conversations: () => req<Conversation[]>("/conversations"),
  messages: (id: string) => req<Message[]>(`/conversations/${id}/messages`),
  updateConversation: (id: string, body: { title?: string; pinned?: boolean; archived?: boolean }) =>
    req<Conversation>(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  archivedConversations: () => req<Conversation[]>("/conversations?archived=true"),
  regenerate: (id: string) => req<TurnResult>(`/conversations/${id}/regenerate`, { method: "POST" }),
  editMessage: (id: string, msgId: string, message: string) =>
    req<TurnResult>(`/conversations/${id}/messages/${msgId}/edit`, { method: "POST", body: JSON.stringify({ message }) }),
  branch: (id: string, message_id: string) =>
    req<Conversation>(`/conversations/${id}/branch`, { method: "POST", body: JSON.stringify({ message_id }) }),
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
  createMission: (objective: string, kind: MissionKind, require_checkpoint_approval: boolean, contract: string[] = []) =>
    req<Mission>("/missions", { method: "POST", body: JSON.stringify({ objective, kind, require_checkpoint_approval, contract }) }),
  contractTemplates: () => req<Record<string, string[]>>("/missions/contract-templates"),
  cancelMission: (id: string) => req<Mission>(`/missions/${id}/cancel`, { method: "POST" }),
  retryMission: (id: string) => req<Mission>(`/missions/${id}/retry`, { method: "POST" }),
  steerMission: (id: string, instruction: string, attachment_ids: string[] = []) =>
    req<Mission>(`/missions/${id}/steer`, { method: "POST", body: JSON.stringify({ instruction, attachment_ids }) }),
  approvalRules: () => req<ApprovalRule[]>("/approvals/rules"),
  setApprovalRules: (rules: Record<string, string>) =>
    req<ApprovalRule[]>("/approvals/rules", { method: "PUT", body: JSON.stringify({ rules }) }),
  offline: () => req<OfflineReport>("/system/offline"),
  integrations: () => req<Integration[]>("/integrations"),
  setIntegration: (id: string, enabled: boolean) => req<Integration>(`/integrations/${id}`, { method: "PATCH", body: JSON.stringify({ enabled }) }),
  undoPreview: (id: string) => req<UndoPreview>(`/missions/${id}/undo/preview`),
  undoMission: (id: string) => req<UndoResult>(`/missions/${id}/undo`, { method: "POST" }),
  missionFile: async (id: string, name: string): Promise<string> => {
    const res = await fetch(`${API_ROOT}/missions/${id}/files/${encodeURIComponent(name)}`, { headers: await authHeaders() });
    if (!res.ok) throw await toError(res);
    return res.text();
  },
  missionSite: (id: string) => req<MissionSite>(`/missions/${id}/site`),
  missionEvidence: async (id: string, name: string): Promise<string> => {
    const res = await fetch(`${API_ROOT}/missions/${id}/evidence/${encodeURIComponent(name)}`, { headers: await authHeaders() });
    if (!res.ok) throw await toError(res);
    return URL.createObjectURL(await res.blob());
  },
  // ---- Milestone 8: backups ---------------------------------------------------------------
  backups: () => req<{ config: { auto: boolean; keep: number; folder: string; last_auto: string | null };
    backups: { path: string; name: string; bytes: number; encrypted: boolean; modified: string }[] }>("/backups"),
  createBackup: (password: string | null) =>
    req<{ path: string; encrypted: boolean; bytes: number; files: number }>("/backups", { method: "POST", body: JSON.stringify({ password }) }),
  verifyBackup: (path: string, password: string | null) =>
    req<{ ok: boolean; created_at: string; files: number }>("/backups/verify", { method: "POST", body: JSON.stringify({ path, password }) }),
  restoreBackup: (path: string, password: string | null) =>
    req<{ restored_from: string; safety_backup: string; note: string }>("/backups/restore", { method: "POST", body: JSON.stringify({ path, password, confirm: "RESTORE" }) }),
  backupConfig: (c: { auto: boolean; keep: number; folder: string | null }) =>
    req<unknown>("/backups/config", { method: "PUT", body: JSON.stringify(c) }),
  encryption: () => req<{ enabled: boolean; available: boolean; keychain: boolean; key_present: boolean | null; note: string }>("/system/encryption"),
  setEncryption: (confirm: "ENCRYPT" | "DECRYPT") =>
    req<{ enabled: boolean }>("/system/encryption", { method: "POST", body: JSON.stringify({ confirm }) }),
  updates: () => req<{ last: UpdateCheck | null }>("/system/updates"),
  checkUpdates: () => req<UpdateCheck>("/system/updates/check", { method: "POST" }),
  // ---- Milestone 6: connections ---------------------------------------------------------
  connectors: () => req<Connector[]>("/connectors"),
  connectGithub: (repos: string[], token: string | null) =>
    req<Connector>("/connectors/github", { method: "PUT", body: JSON.stringify({ repos, token }) }),
  connectEmail: (b: { address: string; app_password: string | null; smtp_host: string; smtp_port: number; imap_host: string; imap_port: number; display_name: string }) =>
    req<Connector>("/connectors/email", { method: "PUT", body: JSON.stringify(b) }),
  disconnect: (name: string) => req<{ disconnected: string }>(`/connectors/${name}`, { method: "DELETE" }),
  requestTool: (tool: string, agent_id: string, args: Record<string, unknown>, summary = "") =>
    req<{ status: string; reason?: string; result?: { ok: boolean; output: string; error: string }; approval?: Approval }>(
      `/tools/${tool}/request`, { method: "POST", body: JSON.stringify({ agent_id, arguments: args, summary }) }),
  // ---- Milestone 5 ----------------------------------------------------------------------
  world: () => req<WorldGraph>("/world"),
  addEntity: (e: { type: Entity["type"]; name: string; notes?: string }) =>
    req<Entity>("/world/entities", { method: "POST", body: JSON.stringify(e) }),
  patchEntity: (id: string, patch: { name?: string; notes?: string; confirmed?: boolean }) =>
    req<Entity>(`/world/entities/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteEntity: (id: string) => req<{ deleted: string }>(`/world/entities/${id}`, { method: "DELETE" }),
  relate: (source_id: string, target_id: string, kind: string) =>
    req<Relation>("/world/relations", { method: "POST", body: JSON.stringify({ source_id, target_id, kind }) }),
  unrelate: (id: string) => req<{ deleted: string }>(`/world/relations/${id}`, { method: "DELETE" }),
  syncWorld: () => req<{ synced_from_profile: number; extracted_added: number; extracted_reason: string }>("/world/sync", { method: "POST" }),
  skills: () => req<Skill[]>("/skills"),
  createSkill: (mission_id: string, name: string, description: string, objective_template: string | null) =>
    req<Skill>("/skills", { method: "POST", body: JSON.stringify({ mission_id, name, description, objective_template }) }),
  runSkill: (id: string, values: Record<string, string>, require_checkpoint_approval = true) =>
    req<Mission>(`/skills/${id}/run`, { method: "POST", body: JSON.stringify({ values, require_checkpoint_approval }) }),
  deleteSkill: (id: string) => req<{ deleted: string }>(`/skills/${id}`, { method: "DELETE" }),
  reviseSkill: (id: string, name: string, description: string, objective_template: string) =>
    req<Skill>(`/skills/${id}`, { method: "PUT", body: JSON.stringify({ name, description, objective_template }) }),
  recordingActive: () => req<{ recording: Recording | null }>("/skill-recordings/active"),
  startRecording: (name: string) => req<Recording>("/skill-recordings", { method: "POST", body: JSON.stringify({ name }) }),
  stopRecording: (id: string) => req<RecordingDraft>(`/skill-recordings/${id}/stop`, { method: "POST" }),
  discardRecording: (id: string) => req<unknown>(`/skill-recordings/${id}/discard`, { method: "POST" }),
  testRecording: (id: string, answers: RecAnswer[]) =>
    req<RecordingTest>(`/skill-recordings/${id}/test`, { method: "POST", body: JSON.stringify({ answers }) }),
  saveRecording: (id: string, name: string, description: string, answers: RecAnswer[]) =>
    req<Skill>(`/skill-recordings/${id}/save`, { method: "POST", body: JSON.stringify({ name, description, answers }) }),
  studioTools: () => req<{ grantable: string[]; note: string }>("/studio/tools"),
  createAgent: (a: CustomAgentIn) => req<Agent>("/studio/agents", { method: "POST", body: JSON.stringify(a) }),
  updateAgent: (id: string, a: CustomAgentIn) => req<Agent>(`/studio/agents/${id}`, { method: "PUT", body: JSON.stringify(a) }),
  deleteAgent: (id: string) => req<{ deleted: string }>(`/studio/agents/${id}`, { method: "DELETE" }),
  workspaces: () => req<WorkspaceT[]>("/workspaces"),
  createWorkspace: (w: { name: string; description: string; context: string; folder: string | null; color: string }) =>
    req<WorkspaceT>("/workspaces", { method: "POST", body: JSON.stringify(w) }),
  updateWorkspace: (id: string, w: { name: string; description: string; context: string; folder: string | null; color: string }) =>
    req<WorkspaceT>(`/workspaces/${id}`, { method: "PUT", body: JSON.stringify(w) }),
  archiveWorkspace: (id: string) => req<{ archived: string }>(`/workspaces/${id}`, { method: "DELETE" }),
  setActiveWorkspace: (workspace_id: string | null) =>
    req<{ workspace: WorkspaceT | null }>("/workspaces/active", { method: "PUT", body: JSON.stringify({ workspace_id }) }),
  suggestions: (status = "pending") => req<Suggestion[]>(`/dream/suggestions?status=${status}`),
  runDream: () => req<{ added: number; last_run: string }>("/dream/run", { method: "POST" }),
  decideSuggestion: (id: string, accept: boolean) =>
    req<Suggestion & { result: { navigate: string | null; mission?: string; url?: string | null } }>(`/dream/suggestions/${id}/decide`, { method: "POST", body: JSON.stringify({ accept }) }),
  modelRouting: () => req<ModelRouting>("/models/routing"),
  setModelRouting: (r: ModelRouting["routing"]) => req<ModelRouting>("/models/routing", { method: "PUT", body: JSON.stringify(r) }),
  watch: () => req<WatchStatus>("/watch"),
  setWatch: (c: WatchStatus["config"]) => req<WatchStatus>("/watch", { method: "PUT", body: JSON.stringify(c) }),
  checkWatch: () => req<{ new: number; notified: number; held: number; digest: number; quiet: boolean; errors: string[] }>("/watch/check", { method: "POST" }),
  evolution: (weeks = 8) => req<Evolution>(`/evolution?weeks=${weeks}`),
  simulate: (objective: string, kind: MissionKind, require_checkpoint_approval: boolean) =>
    req<Simulation>("/simulate", { method: "POST", body: JSON.stringify({ objective, kind, require_checkpoint_approval }) }),
  startSimulated: (s: Simulation, require_checkpoint_approval: boolean) =>
    req<Mission>("/simulate/start", { method: "POST", body: JSON.stringify({ objective: s.objective, kind: s.kind, plan: s.plan, require_checkpoint_approval }) }),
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

export interface UpdateCheck { checked_at: string; current_version: string; current_commit: string | null; repo: string;
  update_available: boolean; latest: string | null; url: string | null; error: string; how_to_update: string }

export interface SiteCheck { check: string; passed: boolean; detail: string; severity: "error" | "warning" | "info"; screenshot?: string }
export interface MissionSite { exists: boolean; html?: string; path?: string; checks?: SiteCheck[]; screenshots?: string[]; package?: string | null }

export interface Recording { id: string; name: string; status: string; started_at: string }
export interface RecQuestion { id: string; step: number; argument: string; value: string; kind: string; suggested_param: string; question: string }
export interface RecordingDraft { recording: Recording; steps: { idx: number; tool: string; agent_id: string; title: string }[]; questions: RecQuestion[]; problems: string[] }
export interface RecAnswer { question_id: string; choice: "fixed" | "param"; param?: string }
export interface RecordingTest { ok: boolean; parameters: string[]; steps: { step: number; tool: string; ok: boolean; decision?: string; detail: string }[] }

export interface WatchStatus {
  config: { github: boolean; email: boolean; important_senders: string[]; quiet_start: number; quiet_end: number; daily_limit: number; interval_minutes: number };
  last_check: string | null; notified_today: number; quiet_now: boolean;
  sources: { id: string; enabled: boolean; connected: boolean; repos?: string[] }[];
}

export interface ModelRouting {
  routing: { local_model: string; cloud: string; cloud_for: "hard" | "all" | "fallback"; share_context: boolean; models: Record<string, string>; num_ctx: number; gateway_url?: string };
  default_local_model: string; free_tier_notice: string;
  providers: { id: string; label: string; model: string; default_model: string; key_set: boolean; cooling_down: boolean; free: boolean; key_url: string; note: string; secret: string; base_url?: string }[];
}

export interface TmChange { id: string; tool: string; action: "created" | "modified" | "deleted"; path: string; undone_at: string | null; created_at: string }
export interface NotUndoable { tool: string; at: string; note: string }
export interface UndoPreview { mission_id: string; changes: TmChange[]; not_undoable: NotUndoable[]; conflicts: string[] }
export interface UndoResult { undone: number; failed: { id: string; path?: string; error?: string }[]; not_undoable: NotUndoable[] }
export interface ApprovalRule { action_class: string; label: string; rule: "ask" | "auto" | "block"; options: string[]; tools: string[] }
export interface OfflineReport { online: boolean; summary: string; working: number; total: number; features: { id: string; label: string; works: boolean; reason: string; needs_internet: boolean }[] }
export interface Integration { id: string; label: string; tools: string[]; enabled: boolean; connected: boolean | null; health: string }
