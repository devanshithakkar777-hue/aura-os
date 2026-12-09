/** Shared scene selection (e.g. a mission step picked in 3D), so the 2D panel can follow it. */
let step: string | null = null;
const subs = new Set<() => void>();
export const sceneSelection = {
  setStep(id: string | null) { if (id !== step) { step = id; subs.forEach((f) => f()); } },
  getStep: () => step,
  subscribe(f: () => void) { subs.add(f); return () => { subs.delete(f); }; },
};

/**
 * The part of the window not covered by panels, in CSS pixels from each edge. Screens that lay
 * glass panels over a 3D environment publish it, so the camera frames the scene in the open space.
 */
export interface StageInsets { left: number; right: number; top: number; bottom: number }
let insets: StageInsets | null = null;
const stageSubs = new Set<() => void>();
export const stageInsets = {
  set(next: StageInsets | null) {
    const same = next && insets && next.left === insets.left && next.right === insets.right && next.top === insets.top && next.bottom === insets.bottom;
    if (same || next === insets) return;
    insets = next; stageSubs.forEach((f) => f());
  },
  get: () => insets,
  subscribe(f: () => void) { stageSubs.add(f); return () => { stageSubs.delete(f); }; },
};

/** A tiny shared value with subscribe, for state both a 2D page and its 3D scene use. */
export function sharedValue<T>(initial: T) {
  let v = initial;
  const s = new Set<() => void>();
  return {
    set(next: T) { if (next !== v) { v = next; s.forEach((f) => f()); } },
    get: () => v,
    subscribe(f: () => void) { s.add(f); return () => { s.delete(f); }; },
  };
}
