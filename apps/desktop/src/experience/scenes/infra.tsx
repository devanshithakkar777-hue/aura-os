/**
 * Shared scene infrastructure, used by every environment:
 * frame governor (suspension and frame caps), context-loss guard, camera transitions, FPS probe.
 */
import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { stageInsets } from "./selection";
import { useFrame, useThree } from "@react-three/fiber";
import gsap from "gsap";
import * as THREE from "three";
import { perfStore } from "../quality";
import type { ViewId } from "./view";
export type { ViewId };

/**
 * Invalidates the canvas at a fixed rate when the canvas runs in "demand" mode with a cap
 * (local inference busy, or window unfocused). With fps = 0 nothing is rendered: the scene is
 * suspended and keeps its last frame (used off the Core and when the window is hidden).
 */
export function FrameCap({ fps }: { fps: number }) {
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    if (fps <= 0) return;
    const id = window.setInterval(() => invalidate(), 1000 / fps);
    return () => window.clearInterval(id);
  }, [fps, invalidate]);
  return null;
}

/** Counts rendered frames each second (only while mounted) and publishes the real number. */
export function FpsProbe() {
  const frames = useRef(0);
  useFrame(() => { frames.current += 1; });
  useEffect(() => {
    const id = window.setInterval(() => { perfStore.set(frames.current); frames.current = 0; }, 1000);
    return () => { window.clearInterval(id); perfStore.set(null); };
  }, []);
  return null;
}

/**
 * WebGL context-loss recovery. On loss we stop the browser's default (so a restore is possible) and
 * tell the host, which shows the 2D core and remounts the canvas with a fresh context.
 */
export function ContextGuard({ onLost, onRestored }: { onLost: () => void; onRestored: () => void }) {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    const el = gl.domElement;
    const lost = (e: Event) => { e.preventDefault(); onLost(); };
    const restored = () => onRestored();
    el.addEventListener("webglcontextlost", lost);
    el.addEventListener("webglcontextrestored", restored);
    return () => { el.removeEventListener("webglcontextlost", lost); el.removeEventListener("webglcontextrestored", restored); };
  }, [gl, onLost, onRestored]);
  return null;
}

export const HOME_CAMERA = new THREE.Vector3(0, 2.3, 10.4);
const ARRIVAL = new THREE.Vector3(0, 5.5, 17);

export interface CameraPreset { pos: THREE.Vector3; target: THREE.Vector3; fog: [number, number] }
const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);
export const VIEWS: Record<ViewId, CameraPreset> = {
  core:         { pos: HOME_CAMERA,       target: V(0, 0.2, 0),  fog: [10, 24] },
  backdrop:     { pos: V(0, 3.4, 15.5),   target: V(0, 0.2, 0),  fog: [10, 24] },
  operations:   { pos: V(0, 6.4, 13.6),   target: V(0, 0.4, 0),  fog: [15, 38] },
  intelligence: { pos: V(0, 1.4, 12.4),   target: V(0, 0.2, 0),  fog: [12, 30] },
  knowledge:    { pos: V(0, 3.2, 11.4),   target: V(0, 0.1, 0),  fog: [12, 32] },
  "digital-env": { pos: V(0, 4.6, 10.4),  target: V(0, 0.3, 0),  fog: [11, 28] },
  forge:        { pos: V(0, 5.2, 11.2),    target: V(0, 0.6, 0),  fog: [10, 26] },
  simulation:   { pos: V(0, 6.2, 8.8),    target: V(0, 0.2, 0),  fog: [10, 26] },
  tasks:         { pos: V(0, 5.6, 10.8),  target: V(0, 0.6, 0.2), fog: [12, 28] },
  archive:       { pos: V(0, 2.6, 9.6),  target: V(0, 2.2, 0),   fog: [10, 26] },
  vault:         { pos: V(0, 8.6, 11.6),  target: V(0, 0.4, 0),   fog: [14, 34] },
  "engine-room": { pos: V(0, 3.6, 10.4),  target: V(0, 1.3, 0.4), fog: [12, 28] },
  hub:           { pos: V(0, 6.4, 10.2),  target: V(0, 0.3, 0),   fog: [12, 30] },
  identity:      { pos: V(0, 2.6, 11.4),  target: V(0, 0.8, 0),   fog: [12, 30] },
  dream:         { pos: V(0, 4.6, 13.6),  target: V(0, 1.2, 0),   fog: [14, 34] },
};

/**
 * Camera transitions between environments. Leaving: the camera dives toward the centre of the
 * current place ("the space expands"). Arriving: it pulls back out to the new place's resting
 * view. First open of the Core: a short arrival. Moves are under a second and are skipped when
 * transitions are off or motion is reduced.
 */
export function CameraRig({ view, leaving, enabled }: { view: ViewId; leaving: boolean; enabled: boolean }) {
  const camera = useThree((s) => s.camera);
  const get = useThree((s) => s.get);
  const first = useRef(true);
  const prevView = useRef(view);
  const tween = useRef<gsap.core.Tween | null>(null);
  // controls register after this component mounts, so read them lazily
  const controls = useCallback(() => get().controls as unknown as { update?: () => void; target?: THREE.Vector3 } | null, [get]);
  const update = useCallback(() => controls()?.update?.(), [controls]);
  const fly = useCallback((to: THREE.Vector3, duration: number, ease: string) => {
    tween.current?.kill();
    tween.current = gsap.to(camera.position, { x: to.x, y: to.y, z: to.z, duration, ease, onUpdate: update });
  }, [camera, update]);

  useEffect(() => {
    const p = VIEWS[view];
    const snap = () => { tween.current?.kill(); camera.position.copy(p.pos); controls()?.target?.copy(p.target); camera.lookAt(p.target); update(); };
    if (first.current) {
      first.current = false;
      if (enabled && view === "core" && !sessionStorage.getItem("aura.arrived")) {
        sessionStorage.setItem("aura.arrived", "1");
        camera.position.copy(ARRIVAL);
        fly(p.pos, 1.6, "power3.out");
      } else if (view !== "core") snap();
      sessionStorage.setItem("aura.arrived", "1");
    } else if (prevView.current !== view) {
      if (!enabled || view === "backdrop") snap();
      else {
        controls()?.target?.copy(p.target);
        camera.position.copy(p.target.clone().lerp(p.pos, 0.4));
        fly(p.pos, 0.85, "power3.out");
      }
    }
    prevView.current = view;
  }, [view, enabled, camera, controls, update, fly]);

  useEffect(() => {
    if (!leaving || !enabled) return;
    const t = controls()?.target ?? VIEWS[view].target;
    fly(camera.position.clone().lerp(t, 0.62), 0.55, "power2.in");
  }, [leaving]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { tween.current?.kill(); }, []);
  return null;
}

/**
 * Frames the scene in the open part of the window when glass panels cover the sides: the camera
 * renders as if the open area were the whole viewport, and the scene still extends behind the panels.
 */
export function StageFrame({ enabled }: { enabled: boolean }) {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  const ins = useSyncExternalStore(stageInsets.subscribe, stageInsets.get);
  useEffect(() => {
    const W = size.width, H = size.height;
    const sw = ins ? W - ins.left - ins.right : 0, sh = ins ? H - ins.top - ins.bottom : 0;
    if (enabled && ins && sw > 160 && sh > 160) {
      (camera as unknown as { manual: boolean }).manual = true;
      camera.aspect = sw / sh;
      camera.setViewOffset(sw, sh, -ins.left, -ins.top, W, H);
    } else {
      (camera as unknown as { manual: boolean }).manual = false;
      camera.clearViewOffset();
      camera.aspect = W / H;
    }
    camera.updateProjectionMatrix();
    invalidate();
  }, [enabled, ins, size.width, size.height, camera, invalidate]);
  useEffect(() => () => { camera.clearViewOffset(); (camera as unknown as { manual: boolean }).manual = false; }, [camera]);
  return null;
}
