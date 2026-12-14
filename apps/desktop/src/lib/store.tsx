import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, type Attachment, type PickedFile } from "./api";
import type {
  Activity, Agent, Approval, CoreState, ConverseResult, Dashboard, Health, Message, Metrics, Mission, MissionKind, ModelStatus, Overview, Route, Screen, Suggestion, Task, TurnResult, VoiceStatus, WorkspaceT,
} from "./types";
import { useVoice } from "../voice/useVoice";

export const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

interface Settings {
  reducedEffects: boolean;
  speakTypedReplies: boolean;
}

function loadSettings(): Settings {
  // Respect Windows "Animation effects" off / prefers-reduced-motion on first run.
  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  try {
    return { reducedEffects: reduced, speakTypedReplies: false, ...JSON.parse(localStorage.getItem("aura.settings") ?? "{}") };
  } catch {
    return { reducedEffects: reduced, speakTypedReplies: false };
  }
}

async function notify(title: string, body: string) {
  if (!isTauri || !document.hidden) return;
  try {
    const n = await import("@tauri-apps/plugin-notification");
    if (!(await n.isPermissionGranted()) && (await n.requestPermission()) !== "granted") return;
    n.sendNotification({ title, body });
  } catch { /* notifications unavailable */ }
}

/** Your local calendar date (due dates are local, not UTC). */
export function localDate(d = new Date()): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function useAuraState() {
  const [online, setOnline] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [models, setModels] = useState<ModelStatus | null>(null);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(localStorage.getItem("aura.conversation"));
  const [coreState, setCoreState] = useState<CoreState>("idle");
  const [notice, setNotice] = useState<string | null>(null);
  // files attached to the next message (uploaded and processed on this PC as soon as you add them)
  const [pending, setPending] = useState<Attachment[]>([]);
  const [streaming, setStreaming] = useState<{ sid: string | null; user: string; text: string } | null>(null);
  const streamingRef = useRef(streaming);
  streamingRef.current = streaming;
  const [uploading, setUploading] = useState(0);
  const [route, setRoute] = useState<Route | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard>("command");
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [halted, setHalted] = useState(false);
  const [screen, setScreen] = useState<Screen>("command");
  const [onboarded, setOnboarded] = useState<boolean | null>(null);
  const [missions, setMissions] = useState<Mission[]>([]);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [composer, setComposer] = useState<{ kind: MissionKind; objective: string } | null>(null);
  const [focusMission, setFocusMission] = useState<string | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceT[]>([]);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const seenApprovals = useRef<Set<string> | null>(null);
  const seenSuggestions = useRef<Set<string> | null>(null);
  const [settings, setSettingsState] = useState<Settings>(loadSettings);
  const levelRef = useRef(0);
  const convRef = useRef(conversationId);
  const execTimer = useRef<number>(0);

  const setSettings = (patch: Partial<Settings>) =>
    setSettingsState((s) => {
      const next = { ...s, ...patch };
      localStorage.setItem("aura.settings", JSON.stringify(next));
      return next;
    });

  useEffect(() => {
    convRef.current = conversationId;
    if (conversationId) localStorage.setItem("aura.conversation", conversationId);
    else localStorage.removeItem("aura.conversation");
  }, [conversationId]);

  const refresh = useCallback(async () => {
    try {
      const [h, t, a, act, sys, ms, ov, ws, sg] = await Promise.all([
        api.health(), api.tasks(), api.approvals("pending"), api.activity(60), api.system(), api.missions(),
        api.overview(localDate()), api.workspaces().catch(() => []), api.suggestions().catch(() => []),
      ]);
      setHealth(h); setTasks(t); setApprovals(a); setActivity(act); setHalted(sys.halted); setMissions(ms); setOverview(ov);
      setWorkspaces(ws); setSuggestions(sg);
      if (seenApprovals.current) {
        const fresh = a.filter((x) => !seenApprovals.current!.has(x.id));
        if (fresh.length) void notify("AURA needs your approval", `${fresh[0].action_type}: ${fresh[0].summary.slice(0, 120)}`);
      }
      seenApprovals.current = new Set(a.map((x) => x.id));
      if (seenSuggestions.current) {
        const alert = sg.find((x) => !seenSuggestions.current!.has(x.id) && (x.action as { notify?: boolean }).notify);
        if (alert) void notify(alert.kind === "reminder" ? "A gentle nudge from AURA" : "AURA noticed something", alert.title.slice(0, 140));
      }
      seenSuggestions.current = new Set(sg.map((x) => x.id));
      setOnline(true);
    } catch {
      setOnline(false);
    }
  }, []);

  // Initial load + polling (backend may still be starting when the window opens).
  useEffect(() => {
    let alive = true;
    const boot = async () => {
      try {
        const [ag, m, v] = await Promise.all([api.agents(), api.models(), api.voiceStatus()]);
        if (!alive) return;
        setAgents(ag); setModels(m); setVoiceStatus(v);
        api.getProfile().then((p) => setOnboarded(Boolean(p.onboarding_complete))).catch(() => setOnboarded(true));
        if (convRef.current) setMessages(await api.messages(convRef.current).catch(() => { setConversationId(null); return []; }));
        await refresh();
      } catch {
        if (alive) window.setTimeout(boot, 1500);
      }
    };
    void boot();
    const id = window.setInterval(() => {
      void refresh();
      api.models().then(setModels).catch(() => undefined);
    }, 5000);
    const metricsTick = () => { if (!document.hidden) api.metrics().then(setMetrics).catch(() => undefined); };
    metricsTick();
    const mid = window.setInterval(metricsTick, 3000);
    return () => { alive = false; window.clearInterval(id); window.clearInterval(mid); };
  }, [refresh]);

  const flash = (state: CoreState, ms: number) => {
    window.clearTimeout(execTimer.current);
    setCoreState(state);
    execTimer.current = window.setTimeout(() => setCoreState((s) => (s === state ? "idle" : s)), ms);
  };

  const applyTurn = useCallback((r: TurnResult) => {
    setConversationId(r.conversation_id);
    setMessages((prev) => {
      const base = convRef.current === r.conversation_id ? prev : [];
      return [...base.filter((m) => m.id !== r.user_message.id), r.user_message, r.assistant_message];
    });
    setRoute(r.route);
    if (r.blocked.length) setNotice(`Blocked: ${r.blocked.join("; ")}`);
    if (r.tasks_created.length || r.approvals_requested.length || r.approval_decision) flash("executing", 1800);
    void refresh();
  }, [refresh]);

  const onStage = useCallback((stage: "listening" | "thinking" | "speaking" | "idle" | "error", note?: string) => {
    if (stage === "error") { flash("error", 4000); setNotice(note ?? "Something went wrong"); return; }
    if (note) setNotice(note);
    setCoreState((s) => (stage === "idle" && s === "executing" ? s : stage));
  }, []);

  const onVoiceResult = useCallback((r: ConverseResult) => { if (r.result) applyTurn(r.result); }, [applyTurn]);

  const voice = useVoice({
    levelRef,
    getConversationId: () => convRef.current,
    onStage,
    onResult: onVoiceResult,
    wakeAvailable: Boolean(voiceStatus?.wake_word),
  });

  const attach = useCallback(async (files: PickedFile[]) => {
    if (!files.length) return;
    setUploading((n) => n + files.length);
    try {
      const r = await api.uploadFiles(files, convRef.current);
      setPending((p) => [...p, ...r.attachments]);
      const bad = r.attachments.length - (r.summary.ready ?? 0);
      if (bad) setNotice(`${bad} of ${r.attachments.length} file(s) can't be read; hover a chip to see why.`);
    } catch (err) {
      setNotice((err as Error).message);
    } finally {
      setUploading((n) => Math.max(0, n - files.length));
    }
  }, []);

  const removeAttachment = useCallback(async (id: string) => {
    setPending((p) => p.filter((x) => x.id !== id));
    try { await api.deleteAttachment(id); } catch { /* already gone */ }
  }, []);

  const sendText = useCallback(async (text: string, agentId?: string | null) => {
    const files = pending.filter((x) => x.status === "ready").map((x) => x.id);
    const msg = text.trim() || (files.length ? "Please look at the attached file(s)." : "");
    if (!msg) return;
    voice.stopSpeaking();
    setCoreState("thinking");
    setNotice(null);
    try {
      setChatOpen(true);  // show the conversation as soon as you send, so the reply is visible
      setStreaming({ sid: null, user: msg, text: "" });
      let r: TurnResult;
      try {
        r = await api.chatStream(msg, convRef.current, agentId ?? null, files,
          (sid) => setStreaming((s) => (s ? { ...s, sid } : s)),
          (t) => setStreaming((s) => (s ? { ...s, text: s.text + t } : s)));
      } finally { setStreaming(null); }
      setPending([]);
      applyTurn(r);
      if (settings.speakTypedReplies) await voice.speak(r.speak_text, r.language);
      else setCoreState((s) => (s === "thinking" ? "idle" : s));
    } catch (err) {
      flash("error", 4000);
      setNotice((err as Error).message);
    }
  }, [applyTurn, settings.speakTypedReplies, voice, pending]);

  const stopReply = useCallback(() => {
    const sid = streamingRef.current?.sid;
    if (sid) void api.stopStream(sid).catch(() => undefined);
  }, []);

  const newConversation = () => { setConversationId(null); setMessages([]); setRoute(null); };
  const openConversation = async (id: string) => { setConversationId(id); setMessages(await api.messages(id)); setChatOpen(true); };

  const decide = async (id: string, decision: "approve" | "reject") => {
    try {
      await (decision === "approve" ? api.approve(id) : api.reject(id));
      flash("executing", 1200);
    } catch (err) { setNotice((err as Error).message); }
    void refresh();
  };

  const emergencyStop = useCallback(async () => {
    voice.stopSpeaking();
    if (!voice.muted) voice.toggleMute();
    try { await api.emergencyStop(); } catch { /* backend may be down */ }
    setHalted(true);
    flash("error", 3000);
    setNotice("Emergency stop: microphone off, pending approvals cancelled, actions paused.");
    void refresh();
  }, [refresh, voice]);

  // Poll faster while a mission is running so progress animates in near real time.
  const missionRunning = missions.some((m) => m.status === "running" || m.status === "planning");
  useEffect(() => {
    if (!missionRunning) return;
    const id = window.setInterval(() => { api.missions().then(setMissions).catch(() => undefined); }, 1500);
    return () => window.clearInterval(id);
  }, [missionRunning]);

  const startMission = async (objective: string, kind: MissionKind, checkpoint: boolean, contract: string[] = []) => {
    const m = await api.createMission(objective, kind, checkpoint, contract);
    setComposer(null);
    setFocusMission(m.id);
    flash("executing", 1500);
    void refresh();
    return m;
  };

  const reloadAgents = useCallback(async () => { setAgents(await api.agents()); }, []);
  const activeWorkspace = workspaces.find((w) => w.active) ?? null;
  const switchWorkspace = async (id: string | null) => {
    await api.setActiveWorkspace(id);
    setNotice(id ? `Workspace: ${workspaces.find((w) => w.id === id)?.name}. New chats, tasks and missions go here.` : "No workspace: everything is shown.");
    void refresh();
  };
  const decideSuggestion = async (id: string, accept: boolean) => {
    try {
      const r = await api.decideSuggestion(id, accept);
      if (r.result.mission) setFocusMission(r.result.mission);
      if (accept && r.result.navigate) setScreen(r.result.navigate as Screen);
      if (accept && r.result.url) {
        await navigator.clipboard?.writeText(r.result.url).catch(() => undefined);
        setNotice(`Evidence link copied, paste it in your browser: ${r.result.url}`);
      }
    } catch (err) { setNotice((err as Error).message); }
    void refresh();
  };

  const resume = async () => { await api.resume(); setHalted(false); setNotice(null); void refresh(); };

  // Tray menu "Emergency stop" arrives as a Tauri event.
  useEffect(() => {
    if (!isTauri) return;
    let unlisten: (() => void) | undefined;
    let unlistenStatus: (() => void) | undefined;
    void import("@tauri-apps/api/event").then(({ listen }) => {
      void listen("aura://emergency-stop", () => void emergencyStop()).then((u) => { unlisten = u; });
      void listen<string>("aura://backend-status", (e) => setNotice(e.payload === "failed"
        ? "AURA Core keeps crashing and was not restarted. See %LOCALAPPDATA%\\AURA\\logs\\aura.log."
        : "AURA Core stopped unexpectedly and is restarting…")).then((u) => { unlistenStatus = u; });
    });
    return () => { unlisten?.(); unlistenStatus?.(); };
  }, [emergencyStop]);

  return {
    online, health, models, voiceStatus, agents, tasks, approvals, activity, messages, conversationId, coreState,
    notice, setNotice, route, dashboard, setDashboard, selectedAgent, setSelectedAgent, chatOpen, setChatOpen,
    settingsOpen, setSettingsOpen, settings, setSettings, levelRef, voice, sendText, newConversation,
    pending, uploading, attach, removeAttachment, streaming, stopReply,
    openConversation, decide, refresh, halted, emergencyStop, resume, screen, setScreen, onboarded, setOnboarded,
    missions, overview, metrics, composer, setComposer, startMission, focusMission, setFocusMission, missionRunning,
    workspaces, activeWorkspace, switchWorkspace, suggestions, decideSuggestion, reloadAgents,
  };
}

export type Aura = ReturnType<typeof useAuraState>;

/** What the core shows: the emergency stop and running missions are real states too. */
export function displayState(a: Aura): CoreState {
  if (a.halted && a.coreState === "idle") return "error";
  if (a.coreState === "idle" && a.missionRunning) return "executing";
  return a.coreState;
}
const Ctx = createContext<Aura | null>(null);

export function AuraProvider({ children }: { children: ReactNode }) {
  const value = useAuraState();
  const memo = useMemo(() => value, [value]);
  return <Ctx.Provider value={memo}>{children}</Ctx.Provider>;
}

export function useAura(): Aura {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAura outside AuraProvider");
  return v;
}
