/**
 * Ambient soundscapes, synthesised live (no audio files). Each environment in the registry gives
 * its own root, filter colour and texture; this slice ships the Core soundscape, and other screens
 * use a quieter, darker version until their environments are built.
 */
import type { AmbientLevel } from "../settings";
import { schedule } from "./synth";

export interface AmbientDef {
  /** Root of the drone in Hz. */
  root: number;
  /** Low-pass cutoff: lower is darker. */
  cutoff: number;
  /** Bell notes for the sparse shimmer layer (Rich only). */
  shimmer: number[];
  /** Relative loudness of this environment's bed. */
  level: number;
}

const LEVEL_GAIN: Record<AmbientLevel, number> = { off: 0, subtle: 0.05, rich: 0.08 };

export class AmbientEngine {
  private nodes: { stop: () => void } | null = null;
  private bed: GainNode | null = null;
  private filter: BiquadFilterNode | null = null;
  private air: GainNode | null = null;
  private oscs: OscillatorNode[] = [];
  private timer = 0;
  private level: AmbientLevel = "off";
  private def: AmbientDef | null = null;
  private ducked = false;

  constructor(private ctx: AudioContext, private out: AudioNode) {}

  /** Apply level, environment, ducking and focus. Cheap to call often. */
  update(level: AmbientLevel, def: AmbientDef, opts: { ducked: boolean; audible: boolean }) {
    const changedEnv = this.def !== def;
    this.level = level; this.def = def; this.ducked = opts.ducked;
    const want = level !== "off" && opts.audible;
    if (!want) { this.fadeOutAndStop(); return; }
    if (!this.nodes) this.start(def);
    else if (changedEnv) this.retune(def);
    this.applyGain();
  }

  private target() {
    if (!this.def) return 0;
    return LEVEL_GAIN[this.level] * this.def.level * (this.ducked ? 0.3 : 1);
  }

  private applyGain() {
    const t = this.ctx.currentTime;
    this.bed?.gain.cancelScheduledValues(t);
    this.bed?.gain.setTargetAtTime(this.target(), t, 0.6);
    this.air?.gain.setTargetAtTime(this.level === "rich" ? 0.012 * (this.def?.level ?? 1) : 0, t, 0.8);
  }

  private start(def: AmbientDef) {
    const ctx = this.ctx;
    const bed = ctx.createGain(); bed.gain.value = 0;
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = def.cutoff; lp.Q.value = 0.7;
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.05;
    const lfoDepth = ctx.createGain(); lfoDepth.gain.value = def.cutoff * 0.35;
    lfo.connect(lfoDepth).connect(lp.frequency);
    lp.connect(bed).connect(this.out);
    const voices: [OscillatorType, number, number, number][] = [
      ["sawtooth", 1, -6, 0.5], ["sawtooth", 1.5, 5, 0.35], ["triangle", 2, 0, 0.4], ["sine", 0.5, 0, 0.6],
    ];
    this.oscs = voices.map(([type, mult, detune, g]) => {
      const o = ctx.createOscillator(); o.type = type; o.frequency.value = def.root * mult; o.detune.value = detune;
      const og = ctx.createGain(); og.gain.value = g;
      o.connect(og).connect(lp); o.start();
      return o;
    });
    // air: soft filtered noise, Rich only
    const noise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const d = noise.getChannelData(0);
    let seed = 7;
    for (let i = 0; i < d.length; i++) { seed = (seed * 16807) % 2147483647; d[i] = (seed / 2147483647) * 2 - 1; }
    const ns = ctx.createBufferSource(); ns.buffer = noise; ns.loop = true;
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 3500; bp.Q.value = 0.6;
    const air = ctx.createGain(); air.gain.value = 0;
    ns.connect(bp).connect(air).connect(this.out); ns.start();
    lfo.start();
    this.bed = bed; this.filter = lp; this.air = air;
    this.nodes = { stop: () => { [...this.oscs, lfo].forEach((o) => { try { o.stop(); } catch { /* already stopped */ } }); try { ns.stop(); } catch { /* */ }
      bed.disconnect(); air.disconnect(); } };
    this.scheduleShimmer();
  }

  private retune(def: AmbientDef) {
    const t = this.ctx.currentTime;
    const mults = [1, 1.5, 2, 0.5];
    this.oscs.forEach((o, i) => o.frequency.setTargetAtTime(def.root * mults[i], t, 1.2));
    this.filter?.frequency.setTargetAtTime(def.cutoff, t, 1.2);
  }

  private scheduleShimmer() {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => {
      if (!this.nodes) return;
      if (this.level === "rich" && this.def && this.def.shimmer.length && !this.ducked) {
        const f = this.def.shimmer[Math.floor(Math.random() * this.def.shimmer.length)];
        const g = 0.018 * this.def.level;
        schedule(this.ctx, { parts: [{ f, a: 0.3, d: 3.5, g, pan: Math.random() * 1.2 - 0.6, fm: { ratio: 2, index: 0.4 } }] },
          this.out, this.ctx.currentTime + 0.05, Math.floor(Math.random() * 1000));
      }
      this.scheduleShimmer();
    }, 6000 + Math.random() * 8000);
  }

  private fadeOutAndStop() {
    if (!this.nodes) return;
    const t = this.ctx.currentTime;
    this.bed?.gain.setTargetAtTime(0, t, 0.4);
    this.air?.gain.setTargetAtTime(0, t, 0.4);
    const nodes = this.nodes;
    this.nodes = null; this.bed = null; this.air = null; this.filter = null; this.oscs = [];
    window.clearTimeout(this.timer);
    window.setTimeout(() => nodes.stop(), 2000);
  }

  dispose() { this.fadeOutAndStop(); }
}
