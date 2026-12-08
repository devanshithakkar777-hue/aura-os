/**
 * Shared scene infrastructure, used by every environment:
 * frame governor (suspension and frame caps), context-loss guard, camera transitions, FPS probe.
 */
import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import gsap from "gsap";
import * as THREE from "three";
import { perfStore } from "../quality";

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
const CORE_CLOSE = new THREE.Vector3(0, 0.7, 4.4);
const ARRIVAL = new THREE.Vector3(0, 5.5, 17);
/** Where the camera rests behind other screens: the Core recedes into a quiet backdrop. */
const BACKDROP = new THREE.Vector3(0, 3.4, 15.5);

/**
 * Camera transitions. Leaving the Core: the camera flies into the orb ("the Core expands") while the
 * next screen fades in. Returning: it pulls back out of the orb. First open: a short arrival.
 * All moves are under a second and are skipped in reduced motion or when transitions are off.
 */
export function CameraRig({ home, enabled }: { home: boolean; enabled: boolean }) {
  const camera = useThree((s) => s.camera);
  const get = useThree((s) => s.get);
  const first = useRef(true);
  const prevHome = useRef(home);
  const tween = useRef<gsap.core.Tween | null>(null);
  useEffect(() => {
    // read controls lazily: OrbitControls registers itself after this component mounts
    const update = () => (get().controls as unknown as { update?: () => void } | null)?.update?.();
    const fly = (to: THREE.Vector3, duration: number, ease: string, onComplete?: () => void) => {
      tween.current?.kill();
      tween.current = gsap.to(camera.position, { x: to.x, y: to.y, z: to.z, duration, ease, onUpdate: update, onComplete });
    };
    if (first.current) {
      first.current = false;
      if (enabled && home && !sessionStorage.getItem("aura.arrived")) {
        sessionStorage.setItem("aura.arrived", "1");
        camera.position.copy(ARRIVAL);
        fly(HOME_CAMERA, 1.6, "power3.out");
      }
    } else if (prevHome.current !== home) {
      if (!enabled) { tween.current?.kill(); camera.position.copy(home ? HOME_CAMERA : BACKDROP); update(); }
      else if (!home) fly(CORE_CLOSE, 0.55, "power2.in", () => { camera.position.copy(BACKDROP); update(); });
      else { camera.position.copy(CORE_CLOSE); fly(HOME_CAMERA, 0.85, "power3.out"); }
    }
    prevHome.current = home;
  }, [home, enabled, camera, get]);
  useEffect(() => () => { tween.current?.kill(); }, []);
  return null;
}
