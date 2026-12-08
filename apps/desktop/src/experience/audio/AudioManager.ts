/**
 * The one place AURA plays sound.
 *
 * - Subscribes to the semantic event bus; components never call playback directly.
 * - No AudioContext exists until sound is enabled AND you have interacted with the window, so
 *   nothing can autoplay (and WebView2's autoplay policy is respected).
 * - Sounds are rendered once per profile richness and cached; the frequent ones are preloaded.
 * - Each play is a lightweight AudioBufferSourceNode on a shared bus; at most MAX_VOICES at once
 *   (oldest stolen), with per-sound cooldowns for duplicate suppression.
 * - Output goes to the Windows default device at the volume Windows gives this app, so the
 *   system mixer, mute and device changes all apply.
 * - Failure is non-fatal: if audio can't start, the manager reports "unavailable" and AURA carries on silently.
 */
import { auraEvents, isAuraEvent, type AuraEventDetail, type AuraEventId } from "../events";
import { baseProfile, DEFAULT_AUDIO, type AudioSettings, type Richness } from "../settings";
import { AmbientEngine, type AmbientDef } from "./ambient";
import { gate } from "./gate";
import { PRELOAD, SOUNDS } from "./sounds";
import { render, toWav } from "./synth";
import { ENVIRONMENTS } from "../scenes/registry";

export type AudioStatus = "off" | "waiting" | "ready" | "unavailable";

const MAX_VOICES = 8;
const LATE_MS = 250;              // a cue that can't start within this is dropped rather than played late
const SUSPEND_AFTER_MS = 30_000;  // suspend the context when hidden and silent

class AudioManagerImpl {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private buses: Record<"ui" | "notification" | "voice" | "ambient", GainNode> | null = null;
  private ambient: AmbientEngine | null = null;
  private cache = new Map<string, Promise<AudioBuffer>>();
  private last = new Map<AuraEventId, number>();
  private voices: AudioBufferSourceNode[] = [];
  private settings: AudioSettings = DEFAULT_AUDIO;
  private interacted = false;
  private unavailableReason: string | null = null;
  private env: AmbientDef = ENVIRONMENTS.command.ambient;
  private ducked = false;
  private suspendTimer = 0;
  private subs = new Set<() => void>();
  private snapshot: { status: AudioStatus; reason: string | null } = { status: "off", reason: null };
  private attached = 0;
  /** For tests and diagnostics: what was played or skipped, newest last. */
  readonly log: { id: AuraEventId; played: boolean; reason: string; at: number }[] = [];

  // ------------------------------------------------------------------ state for React
  subscribe = (fn: () => void) => { this.subs.add(fn); return () => { this.subs.delete(fn); }; };
  getSnapshot = () => this.snapshot;
  private publish() {
    const status: AudioStatus = this.unavailableReason ? "unavailable" : !this.settings.enabled ? "off"
      : this.ctx && this.ctx.state === "running" ? "ready" : this.ctx && document.hidden ? "ready" : "waiting";
    if (status !== this.snapshot.status || this.unavailableReason !== this.snapshot.reason) {
      this.snapshot = { status, reason: this.unavailableReason };
      this.subs.forEach((f) => f());
    }
  }

  // ------------------------------------------------------------------ lifecycle
  /** Wire global listeners once. Returns a cleanup. */
  attach(): () => void {
    if (this.attached++ > 0) return () => { this.attached--; };
    const offBus = auraEvents.on((id, detail) => this.play(id, detail));
    const onGesture = () => { this.interacted = true; if (this.settings.enabled) void this.unlock(); };
    const onClick = (e: MouseEvent) => {
      const el = (e.target as Element | null)?.closest?.("[data-sound]");
      const id = el?.getAttribute("data-sound");
      if (isAuraEvent(id)) auraEvents.emit(id);
    };
    const onChange = (e: Event) => {
      const t = e.target as HTMLInputElement | null;
      if (t?.type === "checkbox" && t.dataset.sound !== "none") auraEvents.emit(t.checked ? "ui.toggle_on" : "ui.toggle_off");
    };
    const onHover = (e: PointerEvent) => {
      const el = (e.target as Element | null)?.closest?.("[data-sound-hover]");
      if (el && !el.contains(e.relatedTarget as Node | null)) auraEvents.emit("ui.hover");
    };
    const onVisibility = () => this.onFocusChange();
    window.addEventListener("pointerdown", onGesture, true);
    window.addEventListener("keydown", onGesture, true);
    document.addEventListener("click", onClick, true);
    document.addEventListener("change", onChange, true);
    document.addEventListener("pointerover", onHover, true);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", onVisibility);
    window.addEventListener("blur", onVisibility);
    return () => {
      if (--this.attached > 0) return;
      offBus();
      window.removeEventListener("pointerdown", onGesture, true);
      window.removeEventListener("keydown", onGesture, true);
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("change", onChange, true);
      document.removeEventListener("pointerover", onHover, true);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("focus", onVisibility);
      window.removeEventListener("blur", onVisibility);
      this.dispose();
    };
  }

  configure(s: AudioSettings) {
    const richnessChanged = baseProfile(s).richness !== baseProfile(this.settings).richness;
    this.settings = s;
    if (richnessChanged) this.cache.clear();
    if (s.enabled && this.interacted) void this.unlock();
    this.applyVolumes();
    this.updateAmbient();
    this.publish();
  }

  /** Called from the "Enable sound" click: that click is the user gesture. */
  async enableFromGesture(next?: AudioSettings) {
    this.interacted = true;
    if (next) this.configure(next);
    await this.unlock();
  }

  private async unlock() {
    if (this.unavailableReason) return;
    try {
      if (!this.ctx) {
        const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (!Ctor) throw new Error("Web Audio is not supported here");
        const ctx = new Ctor({ latencyHint: "interactive" });
        const master = ctx.createGain();
        const comp = ctx.createDynamicsCompressor();   // gentle safety limiter so stacked cues never clip
        comp.threshold.value = -10; comp.ratio.value = 4; comp.attack.value = 0.003; comp.release.value = 0.2;
        master.connect(comp).connect(ctx.destination);
        const bus = () => { const g = ctx.createGain(); g.connect(master); return g; };
        this.ctx = ctx; this.master = master;
        this.buses = { ui: bus(), notification: bus(), voice: bus(), ambient: bus() };
        this.ambient = new AmbientEngine(ctx, this.buses.ambient);
        ctx.onstatechange = () => this.publish();
        this.applyVolumes();
        void this.preload();
        // the gentle activation cue: once per session, when audio first starts
        window.setTimeout(() => auraEvents.emit("intel.activate"), 60);
      }
      if (this.ctx.state === "suspended" && !document.hidden) await this.ctx.resume();
      this.updateAmbient();
    } catch (err) {
      this.unavailableReason = (err as Error).message || "Audio output is unavailable";
      console.warn("AURA audio unavailable:", err);
    }
    this.publish();
  }

  private dispose() {
    this.ambient?.dispose();
    this.voices.forEach((v) => { try { v.stop(); } catch { /* ended */ } });
    this.voices = [];
    void this.ctx?.close().catch(() => undefined);
    this.ctx = null; this.master = null; this.buses = null; this.ambient = null;
    this.cache.clear();
    this.publish();
  }

  // ------------------------------------------------------------------ volume, ambient, focus
  private applyVolumes() {
    if (!this.ctx || !this.buses || !this.master) return;
    const v = this.settings.volumes;
    const t = this.ctx.currentTime;
    const on = this.settings.enabled && !this.settings.muteAll;
    this.master.gain.setTargetAtTime(on ? v.master : 0, t, 0.05);
    this.buses.ui.gain.setTargetAtTime(v.ui, t, 0.05);
    this.buses.notification.gain.setTargetAtTime(v.notification, t, 0.05);
    this.buses.voice.gain.setTargetAtTime(v.voice, t, 0.05);
    this.buses.ambient.gain.setTargetAtTime(this.settings.categories.environment ? v.ambient : 0, t, 0.3);
  }

  private focused() { return !document.hidden && document.hasFocus(); }

  private updateAmbient() {
    if (!this.ambient) return;
    const s = this.settings;
    const audible = s.enabled && !s.muteAll && s.categories.environment && (this.focused() || s.ambientWhenUnfocused);
    this.ambient.update(audible ? s.ambient : "off", this.env, { ducked: this.ducked, audible });
  }

  private onFocusChange() {
    this.updateAmbient();
    window.clearTimeout(this.suspendTimer);
    if (document.hidden && this.ctx) {
      this.suspendTimer = window.setTimeout(() => {
        if (document.hidden && this.voices.length === 0 && !this.settings.alertsWhenUnfocused) void this.ctx?.suspend();
      }, SUSPEND_AFTER_MS);
    } else if (!document.hidden && this.ctx?.state === "suspended" && this.settings.enabled && this.interacted) {
      void this.ctx.resume();
    }
    this.publish();
  }

  setEnvironment(screen: keyof typeof ENVIRONMENTS) {
    const def = ENVIRONMENTS[screen]?.ambient ?? ENVIRONMENTS.command.ambient;
    if (def === this.env) return;
    this.env = def;
    this.updateAmbient();
  }

  /** Lower the ambient bed while you speak or AURA speaks. */
  setDucked(d: boolean) {
    if (d === this.ducked) return;
    this.ducked = d;
    this.updateAmbient();
  }

  /** Gain for AURA's spoken voice (text-to-speech). Works even when interface sounds are off. */
  ttsGain(): number {
    return this.settings.muteAll ? 0 : this.settings.volumes.master * this.settings.volumes.voice;
  }

  // ------------------------------------------------------------------ playback
  private buffer(id: AuraEventId, richness: Richness): Promise<AudioBuffer> {
    const key = `${id}:${richness}`;
    let p = this.cache.get(key);
    if (!p) {
      p = render(SOUNDS[id].recipe, richness, id.length * 31 + 7);
      p.catch(() => this.cache.delete(key));
      this.cache.set(key, p);
    }
    return p;
  }

  private async preload() {
    const r = baseProfile(this.settings).richness;
    for (const id of PRELOAD) await this.buffer(id, r).catch(() => undefined);
  }

  play(id: AuraEventId, detail: AuraEventDetail = {}, opts: { preview?: boolean } = {}) {
    const def = SOUNDS[id];
    if (!def) return;
    const now = performance.now();
    if (!opts.preview) {
      const g = gate(def, this.settings, { focused: this.focused(), now, lastPlayed: this.last.get(id) });
      this.record(id, g.play, g.reason);
      if (!g.play) return;
    }
    if (!this.ctx || !this.buses || this.ctx.state !== "running") {
      if (!opts.preview) this.record(id, false, "audio not started yet");
      return;
    }
    this.last.set(id, now);
    const ctx = this.ctx;
    const bus = this.buses[def.bus];
    const richness = baseProfile(this.settings).richness;
    void this.buffer(id, richness).then((buf) => {
      if (this.ctx !== ctx || !opts.preview && performance.now() - now > LATE_MS) return;
      const src = ctx.createBufferSource();
      src.buffer = buf;
      if (id === "nav.transition" && detail.env && detail.env in ENVIRONMENTS) {
        src.detune.value = ENVIRONMENTS[detail.env as keyof typeof ENVIRONMENTS].navDetune;
      }
      let node: AudioNode = src;
      if (richness === "spatial" && typeof detail.pan === "number") {
        const p = ctx.createStereoPanner(); p.pan.value = Math.max(-1, Math.min(1, detail.pan));
        node = src.connect(p);
      }
      node.connect(bus);
      if (this.voices.length >= MAX_VOICES) { try { this.voices.shift()?.stop(); } catch { /* ended */ } }
      this.voices.push(src);
      src.onended = () => { this.voices = this.voices.filter((v) => v !== src); src.disconnect(); };
      src.start();
    }).catch((err) => this.record(id, false, `render failed: ${(err as Error).message}`));
  }

  /** Play a sound from Settings regardless of category toggles (sound must still be startable). */
  async preview(id: AuraEventId) {
    this.interacted = true;
    await this.unlock();
    if (this.ctx?.state === "suspended") await this.ctx.resume().catch(() => undefined);
    // preview uses current volumes even while "enabled" is off, so you can hear before you choose
    if (this.master && this.ctx) this.master.gain.setTargetAtTime(this.settings.muteAll ? 0 : this.settings.volumes.master, this.ctx.currentTime, 0.01);
    this.play(id, {}, { preview: true });
    if (!this.settings.enabled) window.setTimeout(() => this.applyVolumes(), 2500);
  }

  private record(id: AuraEventId, played: boolean, reason: string) {
    this.log.push({ id, played, reason, at: Date.now() });
    if (this.log.length > 100) this.log.shift();
  }
}

export const audioManager = new AudioManagerImpl();
// Diagnostics for the UI checks: what played and why, and a WAV render of any sound for review.
(window as unknown as { __auraAudio?: unknown }).__auraAudio = {
  log: audioManager.log,
  status: () => audioManager.getSnapshot(),
  ids: () => Object.keys(SOUNDS),
  wav: async (id: AuraEventId, richness: Richness = "rich") => {
    const bytes = new Uint8Array(toWav(await render(SOUNDS[id].recipe, richness, id.length * 31 + 7)));
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(s);
  },
};
