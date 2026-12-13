/**
 * AURA's sound synthesiser. Every interface sound is generated from a small recipe at runtime and
 * rendered once into an AudioBuffer (OfflineAudioContext), then cached and reused. That makes the
 * sounds 100% original, needs no downloaded or licensed audio files, and keeps the install tiny.
 * Randomness is seeded, so a sound is identical every time it plays.
 */
import type { Richness } from "../settings";

export interface Tone {
  kind?: "tone";
  wave?: OscillatorType;
  f: number;            // start frequency (Hz)
  to?: number;          // glide target (Hz)
  at?: number;          // start offset (s)
  a?: number;           // attack (s)
  d: number;            // decay to silence (s)
  g: number;            // peak gain
  pan?: number;
  fm?: { ratio: number; index: number };  // bell-like FM partials
}

export interface Noise {
  kind: "noise";
  at?: number; a?: number; d: number; g: number; pan?: number;
  filter: BiquadFilterType; f: number; to?: number; q?: number;
}

export type Part = Tone | Noise;
export interface Recipe { parts: Part[]; reverb?: number; lowpass?: number }

export const SAMPLE_RATE = 48000;
/** Recipe gains are relative; this brings the set to a comfortable level (loudest cues peak near -5 dBFS). */
export const OUTPUT_GAIN = 3.5;

/** Deterministic PRNG (mulberry32), so noise and reverb are the same every render. */
export function prng(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function partEnd(p: Part): number { return (p.at ?? 0) + (p.a ?? 0.005) + p.d; }

export function recipeLength(r: Recipe, richness: Richness): number {
  const body = Math.max(...r.parts.map(partEnd));
  return body + reverbSeconds(r, richness) * 0.9 + 0.02;
}

function reverbAmount(r: Recipe, richness: Richness) {
  const base = r.reverb ?? 0;
  return richness === "dry" ? base * 0.25 : richness === "spatial" ? Math.min(0.9, base * 1.5) : base;
}
function reverbSeconds(r: Recipe, richness: Richness) {
  return reverbAmount(r, richness) > 0 ? (richness === "spatial" ? 1.8 : richness === "rich" ? 1.2 : 0.5) : 0;
}

/** Transform a recipe for a richness level: dry is shorter, spatial is wider. */
export function shapeFor(r: Recipe, richness: Richness): Recipe {
  if (richness === "rich") return r;
  return {
    ...r,
    parts: r.parts.map((p) => richness === "dry"
      ? { ...p, d: p.d * 0.8 }
      : { ...p, pan: Math.max(-1, Math.min(1, (p.pan ?? 0) * 1.6)) }),
  };
}

function impulse(ctx: BaseAudioContext, seconds: number, seed: number): AudioBuffer {
  const len = Math.max(1, Math.floor(seconds * ctx.sampleRate));
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const rnd = prng(seed + ch * 7919);
    const data = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) {
      const t = i / len;
      data[i] = (rnd() * 2 - 1) * Math.pow(1 - t, 3.2) * (t < 0.01 ? t / 0.01 : 1);
    }
  }
  return buf;
}

function noiseBuffer(ctx: BaseAudioContext, seconds: number, seed: number): AudioBuffer {
  const len = Math.max(1, Math.floor(seconds * ctx.sampleRate));
  const buf = ctx.createBuffer(1, len, ctx.sampleRate);
  const rnd = prng(seed);
  const data = buf.getChannelData(0);
  let last = 0;
  for (let i = 0; i < len; i++) { last = last * 0.6 + (rnd() * 2 - 1) * 0.4; data[i] = last * 1.6; } // soft, slightly pink
  return buf;
}

function envelope(param: AudioParam, at: number, a: number, d: number, g: number) {
  param.setValueAtTime(0, at);
  param.linearRampToValueAtTime(g, at + a);
  param.exponentialRampToValueAtTime(0.0001, at + a + d);
  param.setValueAtTime(0, at + a + d + 0.001);
}

/** Build the recipe's node graph into any audio context, ending at `out`. */
export function schedule(ctx: BaseAudioContext, recipe: Recipe, out: AudioNode, t0 = 0, seed = 1) {
  recipe.parts.forEach((p, i) => {
    const at = t0 + (p.at ?? 0);
    const a = Math.max(0.002, p.a ?? 0.005);
    const amp = ctx.createGain();
    envelope(amp.gain, at, a, p.d, p.g);
    const pan = ctx.createStereoPanner();
    pan.pan.value = p.pan ?? 0;
    amp.connect(pan).connect(out);
    const stop = at + a + p.d + 0.05;
    if (p.kind === "noise") {
      const src = ctx.createBufferSource();
      src.buffer = noiseBuffer(ctx, a + p.d + 0.05, seed * 131 + i);
      const flt = ctx.createBiquadFilter();
      flt.type = p.filter; flt.Q.value = p.q ?? 1.2;
      flt.frequency.setValueAtTime(p.f, at);
      if (p.to) flt.frequency.exponentialRampToValueAtTime(p.to, at + a + p.d);
      src.connect(flt).connect(amp);
      src.start(at); src.stop(stop);
      return;
    }
    const osc = ctx.createOscillator();
    osc.type = p.wave ?? "sine";
    osc.frequency.setValueAtTime(p.f, at);
    if (p.to) osc.frequency.exponentialRampToValueAtTime(p.to, at + a + p.d * 0.6);
    if (p.fm) {
      const mod = ctx.createOscillator();
      const depth = ctx.createGain();
      mod.frequency.setValueAtTime(p.f * p.fm.ratio, at);
      depth.gain.setValueAtTime(p.f * p.fm.index, at);
      depth.gain.exponentialRampToValueAtTime(Math.max(0.01, p.f * p.fm.index * 0.05), at + a + p.d);
      mod.connect(depth).connect(osc.frequency);
      mod.start(at); mod.stop(stop);
    }
    osc.connect(amp);
    osc.start(at); osc.stop(stop);
  });
}

/** Render a recipe to a stereo AudioBuffer. */
export async function render(recipe: Recipe, richness: Richness, seed = 1): Promise<AudioBuffer> {
  const shaped = shapeFor(recipe, richness);
  const len = recipeLength(shaped, richness);
  const ctx = new OfflineAudioContext(2, Math.ceil(len * SAMPLE_RATE), SAMPLE_RATE);
  const master = ctx.createGain();
  master.gain.value = OUTPUT_GAIN;
  let chain: AudioNode = master;
  if (shaped.lowpass) {
    const lp = ctx.createBiquadFilter();
    lp.type = "lowpass"; lp.frequency.value = shaped.lowpass;
    master.connect(lp); chain = lp;
  }
  chain.connect(ctx.destination);
  const wet = reverbAmount(shaped, richness);
  if (wet > 0) {
    const conv = ctx.createConvolver();
    conv.buffer = impulse(ctx, reverbSeconds(shaped, richness), seed + 17);
    const send = ctx.createGain();
    send.gain.value = wet * 0.6;
    master.connect(send).connect(conv).connect(ctx.destination);
  }
  schedule(ctx, shaped, master, 0, seed);
  return ctx.startRendering();
}

/** 16-bit PCM WAV, used to export the sound set for review. */
export function toWav(buf: AudioBuffer): ArrayBuffer {
  const ch = buf.numberOfChannels, len = buf.length, rate = buf.sampleRate;
  const out = new DataView(new ArrayBuffer(44 + len * ch * 2));
  const w = (o: number, s: string) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); out.setUint32(4, 36 + len * ch * 2, true); w(8, "WAVE"); w(12, "fmt ");
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, ch, true); out.setUint32(24, rate, true);
  out.setUint32(28, rate * ch * 2, true); out.setUint16(32, ch * 2, true); out.setUint16(34, 16, true);
  w(36, "data"); out.setUint32(40, len * ch * 2, true);
  const data = Array.from({ length: ch }, (_, c) => buf.getChannelData(c));
  let o = 44;
  for (let i = 0; i < len; i++) for (let c = 0; c < ch; c++) {
    const v = Math.max(-1, Math.min(1, data[c][i]));
    out.setInt16(o, v < 0 ? v * 0x8000 : v * 0x7fff, true); o += 2;
  }
  return out.buffer;
}
