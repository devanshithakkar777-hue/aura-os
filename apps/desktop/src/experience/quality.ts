import type { Quality } from "./settings";

export interface QualityProfile {
  dpr: [number, number];
  particles: number;    // neural particle count
  stars: number;
  sparkles: number;
  streams: number;      // data-stream particles
  bloom: boolean;
  vignette: boolean;
  antialias: boolean;
  detail: number;       // core shell subdivision
  labels: boolean;      // agent labels in 3D
}

export const QUALITY: Record<Quality, QualityProfile> = {
  performance: { dpr: [1, 1], particles: 400, stars: 1200, sparkles: 0, streams: 0, bloom: false, vignette: false, antialias: false, detail: 24, labels: false },
  balanced:    { dpr: [1, 1.5], particles: 1000, stars: 3000, sparkles: 80, streams: 140, bloom: true, vignette: true, antialias: true, detail: 48, labels: true },
  immersive:   { dpr: [1, 2], particles: 1800, stars: 5000, sparkles: 140, streams: 260, bloom: true, vignette: true, antialias: true, detail: 64, labels: true },
};

const ORDER: Quality[] = ["performance", "balanced", "immersive"];

/** Apply the auto-adapt step (0, -1, -2) to the chosen quality. */
export function stepQuality(q: Quality, step: number): Quality {
  return ORDER[Math.max(0, Math.min(ORDER.length - 1, ORDER.indexOf(q) + step))];
}

/** Frame-rate cap while the local model is generating (Ollama shares the RTX 4060 with the UI). */
export const INFERENCE_FPS = 30;
/** Frame-rate cap when the window is visible but not focused. */
export const BACKGROUND_FPS = 15;

/** Tiny external store for the measured frame rate, so a 1 Hz update doesn't re-render the app. */
let fps: number | null = null;
const subs = new Set<() => void>();
export const perfStore = {
  set(v: number | null) { if (v !== fps) { fps = v; subs.forEach((f) => f()); } },
  get: () => fps,
  subscribe(f: () => void) { subs.add(f); return () => { subs.delete(f); }; },
};
