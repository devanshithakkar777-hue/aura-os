/**
 * Semantic event bus for the experience layer.
 *
 * Components and hooks announce WHAT happened ("voice.wake", "mission.completed"); they never play
 * sound or drive animation themselves. The audio manager (and anything else that cares) subscribes.
 * This keeps playback logic in one place instead of scattered through React components.
 */
export const AURA_EVENTS = [
  // navigation
  "nav.transition", "panel.open", "panel.close", "workspace.enter",
  // interaction
  "ui.confirm", "ui.select", "ui.toggle_on", "ui.toggle_off", "ui.hover",
  // intelligence
  "intel.activate", "intel.listen_start", "intel.listen_stop", "intel.thinking", "intel.planning",
  "intel.agent_activate", "intel.agent_handoff", "intel.task_complete",
  // mission
  "mission.created", "mission.started", "mission.checkpoint", "mission.approval_required",
  "mission.approval_granted", "mission.completed", "mission.failed",
  // voice
  "voice.wake", "voice.rec_start", "voice.rec_stop", "voice.stt_done", "voice.speak_start",
  // notifications
  "notify.alert", "notify.background_done", "notify.approval", "notify.warning", "notify.error",
] as const;

export type AuraEventId = (typeof AURA_EVENTS)[number];

export interface AuraEventDetail {
  /** Stereo position -1 (left) .. 1 (right), used by the Immersive profile. */
  pan?: number;
  /** Environment the event belongs to (navigation variants). */
  env?: string;
  /** Short description, for the accessibility announcer and debugging. */
  note?: string;
}

type Listener = (id: AuraEventId, detail: AuraEventDetail) => void;
const listeners = new Set<Listener>();

export const auraEvents = {
  emit(id: AuraEventId, detail: AuraEventDetail = {}) {
    for (const l of listeners) {
      try { l(id, detail); } catch (err) { console.warn("aura event listener failed", err); }
    }
  },
  on(l: Listener): () => void {
    listeners.add(l);
    return () => { listeners.delete(l); };
  },
};

export function isAuraEvent(x: string | null | undefined): x is AuraEventId {
  return !!x && (AURA_EVENTS as readonly string[]).includes(x);
}
