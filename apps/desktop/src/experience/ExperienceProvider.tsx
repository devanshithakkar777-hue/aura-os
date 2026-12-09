import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { MotionConfig } from "framer-motion";
import { useAura } from "../lib/store";
import { deriveVisualState, STATE_LOOK, type VisualState } from "./coreState";
import { auraEvents } from "./events";
import { diffSignals, transientFor, type Snapshot } from "./signals";
import { audioManager, type AudioStatus } from "./audio/AudioManager";
import {
  applyProfile, loadAudio, loadExperience, saveAudio, saveExperience, type AudioSettings, type ExperienceSettings,
} from "./settings";
import { environmentFor, type EnvironmentDef } from "./scenes/registry";

const TRANSIENT_MS = 2800;

function usePrefersReducedMotion() {
  const q = typeof window !== "undefined" ? window.matchMedia?.("(prefers-reduced-motion: reduce)") : undefined;
  const [v, setV] = useState(Boolean(q?.matches));
  useEffect(() => {
    if (!q) return;
    const on = () => setV(q.matches);
    q.addEventListener?.("change", on);
    return () => q.removeEventListener?.("change", on);
  }, [q]);
  return v;
}

function useExperienceState() {
  const a = useAura();
  const [experience, setExperienceState] = useState<ExperienceSettings>(loadExperience);
  const [audio, setAudioState] = useState<AudioSettings>(loadAudio);
  const [transient, setTransient] = useState<"completed" | "error" | null>(null);
  const transientTimer = useRef(0);
  const systemReduced = usePrefersReducedMotion();
  const reducedMotion = experience.motion === "reduced" || (experience.motion === "system" && systemReduced);
  const audioStatus = useSyncExternalStore(audioManager.subscribe, audioManager.getSnapshot);

  const setExperience = useCallback((patch: Partial<ExperienceSettings>) => setExperienceState((s) => {
    const next = { ...s, ...patch }; saveExperience(next); return next;
  }), []);
  const setAudio = useCallback((patch: Partial<AudioSettings> | ((s: AudioSettings) => AudioSettings)) => setAudioState((s) => {
    const next = typeof patch === "function" ? patch(s) : { ...s, ...patch }; saveAudio(next); return next;
  }), []);
  const chooseProfile = useCallback((id: string) => setAudio((s) => applyProfile(s, id)), [setAudio]);

  // audio manager: attach once, keep it configured
  useEffect(() => audioManager.attach(), []);
  useEffect(() => { audioManager.configure(audio); }, [audio]);
  useEffect(() => { audioManager.setEnvironment(a.screen); }, [a.screen]);
  useEffect(() => { audioManager.setDucked(a.coreState === "speaking" || a.coreState === "listening"); }, [a.coreState]);

  const visual: VisualState = deriveVisualState({
    raw: a.coreState, halted: a.halted, online: a.online, pendingApprovals: a.approvals.length, missions: a.missions, transient,
  });

  // each routed chat turn produces a new route object; count them so re-opening a chat doesn't re-fire
  const routeSeq = useRef(0);
  const lastRoute = useRef(a.route);
  if (a.route !== lastRoute.current) { lastRoute.current = a.route; if (a.route) routeSeq.current += 1; }
  const routeKey = a.route ? String(routeSeq.current) : null;

  // the data adapter: real app state -> comparable snapshot -> semantic events
  const snap: Snapshot = useMemo(() => ({
    ready: a.online && a.agents.length > 0,
    screen: a.screen, chatOpen: a.chatOpen, settingsOpen: a.settingsOpen, raw: a.coreState, visual,
    missions: Object.fromEntries(a.missions.map((m) => [m.id, {
      status: m.status, done: m.steps.filter((s) => s.status === "done").length,
      agent: m.steps.find((s) => s.status === "running")?.agent_id ?? null }])),
    approvals: a.approvals.map((x) => x.id),
    routeKey,
    routePrimary: a.route?.primary ?? null, routeSupporting: a.route?.supporting.length ?? 0, online: a.online,
    workspace: a.activeWorkspace?.id ?? null,
  }), [a.online, a.agents.length, a.screen, a.chatOpen, a.settingsOpen, a.coreState, visual, a.missions, a.approvals, routeKey, a.route, a.activeWorkspace?.id]);
  const prev = useRef<Snapshot | null>(null);
  useEffect(() => {
    const signals = diffSignals(prev.current, snap);
    prev.current = snap;
    for (const s of signals) auraEvents.emit(s.id, s.detail);
    const t = transientFor(signals);
    if (t) {
      setTransient(t);
      window.clearTimeout(transientTimer.current);
      transientTimer.current = window.setTimeout(() => setTransient(null), TRANSIENT_MS);
    }
  }, [snap]);
  useEffect(() => () => window.clearTimeout(transientTimer.current), []);

  const environment: EnvironmentDef = environmentFor(a.screen);
  const inferenceBusy = a.models?.active === "ollama" && (a.coreState === "thinking" || a.missionRunning);

  return {
    experience, setExperience, audio, setAudio, chooseProfile, audioStatus: audioStatus as { status: AudioStatus; reason: string | null },
    visual, look: STATE_LOOK[visual], reducedMotion, environment, inferenceBusy,
  };
}

export type Experience = ReturnType<typeof useExperienceState>;
const Ctx = createContext<Experience | null>(null);

export function ExperienceProvider({ children }: { children: ReactNode }) {
  const value = useExperienceState();
  return (
    <Ctx.Provider value={value}>
      <MotionConfig reducedMotion={value.reducedMotion ? "always" : "never"}>
        <div className={value.reducedMotion ? "reduce-motion contents" : "contents"}>{children}</div>
      </MotionConfig>
    </Ctx.Provider>
  );
}

export function useExperience(): Experience {
  const v = useContext(Ctx);
  if (!v) throw new Error("useExperience outside ExperienceProvider");
  return v;
}
