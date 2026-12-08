import { useMemo, useRef, type MutableRefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { STATE_LOOK, type VisualState } from "../../coreState";

const C = (s: VisualState) => STATE_LOOK[s].color;

/** Listening: sound-wave rings expanding outward, driven by the live microphone level. */
export function ListeningRings({ active, levelRef }: { active: boolean; levelRef: MutableRefObject<number> }) {
  const rings = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    rings.current?.children.forEach((child, i) => {
      const m = child as THREE.Mesh;
      const mat = m.material as THREE.MeshBasicMaterial;
      const s = (m.userData.s = ((m.userData.s ?? i / 3) + dt * (0.35 + levelRef.current * 0.8)) % 1);
      m.scale.setScalar(1.3 + s * 2.2);
      const target = active ? (1 - s) * 0.55 : 0;
      mat.opacity += (target - mat.opacity) * 0.15;
    });
    if (rings.current) rings.current.visible = active || (rings.current.children[0] as THREE.Mesh & { material: THREE.MeshBasicMaterial }).material.opacity > 0.01;
  });
  return (
    <group ref={rings} rotation={[Math.PI / 2, 0, 0]}>
      {[0, 1, 2].map((i) => (
        <mesh key={i}>
          <ringGeometry args={[0.98, 1.0, 96]} />
          <meshBasicMaterial color={C("listening")} transparent opacity={0} side={THREE.DoubleSide}
            blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
      ))}
    </group>
  );
}

/** Neural particles orbiting the core; their swirl speed and colour follow the state. */
export function NeuralParticles({ state, count, reduced }: { state: VisualState; count: number; reduced: boolean }) {
  const points = useRef<THREE.Points>(null);
  const geo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 1.6 + Math.random() * 1.1;
      const th = Math.random() * Math.PI * 2;
      const ph = Math.acos(2 * Math.random() - 1);
      pos.set([r * Math.sin(ph) * Math.cos(th), r * Math.cos(ph), r * Math.sin(ph) * Math.sin(th)], i * 3);
    }
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    return g;
  }, [count]);
  const target = useMemo(() => new THREE.Color(), []);
  useFrame((_, dt) => {
    if (!points.current) return;
    const fast = STATE_LOOK[state].particles * (reduced ? 0.25 : 1);
    points.current.rotation.y += dt * fast;
    points.current.rotation.z += dt * fast * 0.3;
    const mat = points.current.material as THREE.PointsMaterial;
    const o = state === "thinking" || state === "planning" ? 0.95 : state === "awaiting_approval" ? 0.2 : 0.35;
    mat.opacity += (o - mat.opacity) * 0.08;
    mat.color.lerp(target.set(state === "idle" ? STATE_LOOK.idle.color : C(state)), 0.05);
  });
  return (
    <points ref={points} geometry={geo}>
      <pointsMaterial size={0.035} transparent opacity={0.35} color={C("idle")}
        blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
  );
}

/** Executing: bands of energy flowing around the sphere. */
export function EnergyFlow({ active, reduced }: { active: boolean; reduced: boolean }) {
  const group = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (!group.current) return;
    let visible = false;
    group.current.children.forEach((c, i) => {
      c.rotation.z += dt * (1.5 + i * 0.6) * (i % 2 ? -1 : 1) * (reduced ? 0.25 : 1);
      const mat = (c as THREE.Mesh).material as THREE.MeshBasicMaterial;
      mat.opacity += ((active ? 0.8 : 0) - mat.opacity) * 0.1;
      visible ||= mat.opacity > 0.01;
    });
    group.current.visible = visible;
  });
  return (
    <group ref={group}>
      {[0, 1, 2].map((i) => (
        <mesh key={i} rotation={[Math.PI / 2 + i * 0.7, i * 0.9, 0]}>
          <torusGeometry args={[1.45 + i * 0.12, 0.012, 8, 160, Math.PI * 1.2]} />
          <meshBasicMaterial color={C("executing")} transparent opacity={0}
            blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
      ))}
    </group>
  );
}

/**
 * Planning and thinking: three gyroscope rings. While planning they swing on separate axes and
 * settle into alignment; while thinking they spin fast; otherwise they fade away.
 */
export function Gyro({ state, reduced }: { state: VisualState; reduced: boolean }) {
  const group = useRef<THREE.Group>(null);
  const color = useMemo(() => new THREE.Color(), []);
  useFrame((s, dt) => {
    if (!group.current) return;
    const on = state === "planning" || state === "thinking";
    const t = s.clock.elapsedTime;
    const m = reduced ? 0.25 : 1;
    let visible = false;
    group.current.children.forEach((c, i) => {
      const mat = (c as THREE.Mesh).material as THREE.MeshBasicMaterial;
      mat.opacity += ((on ? 0.55 : 0) - mat.opacity) * 0.06;
      mat.color.lerp(color.set(STATE_LOOK[state].color), 0.06);
      visible ||= mat.opacity > 0.01;
      if (state === "thinking") { c.rotation.x += dt * (1.2 + i * 0.4) * m; c.rotation.y += dt * 0.8 * m; }
      else {
        const swing = Math.sin(t * 0.7 + i * 2.1) * 0.5 * Math.exp(-((t % 6) / 3)); // swings, then settles
        c.rotation.x += ((Math.PI / 2 + swing * m) - c.rotation.x) * 0.04;
        c.rotation.y += dt * 0.3 * m * (i % 2 ? -1 : 1);
      }
    });
    group.current.visible = visible;
  });
  return (
    <group ref={group}>
      {[1.32, 1.42, 1.52].map((r, i) => (
        <mesh key={r} rotation={[i * 0.9, i * 0.6, 0]}>
          <torusGeometry args={[r, 0.006, 6, 180]} />
          <meshBasicMaterial transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} />
        </mesh>
      ))}
    </group>
  );
}

/**
 * Outcome and attention halo. Awaiting approval: a slow, steady pink ring (no flashing).
 * Completed: one green shockwave. Error: a still orange ring.
 */
export function StateHalo({ state, reduced }: { state: VisualState; reduced: boolean }) {
  const ring = useRef<THREE.Mesh>(null);
  const wave = useRef<THREE.Mesh>(null);
  const waveT = useRef(1);
  const prev = useRef<VisualState>(state);
  const color = useMemo(() => new THREE.Color(), []);
  useFrame((s, dt) => {
    if (prev.current !== state) { if (state === "completed") waveT.current = 0; prev.current = state; }
    if (ring.current) {
      const mat = ring.current.material as THREE.MeshBasicMaterial;
      const on = state === "awaiting_approval" || state === "error";
      const pulse = state === "awaiting_approval" && !reduced ? 0.25 + Math.sin(s.clock.elapsedTime * 1.4) * 0.15 : 0.35;
      mat.opacity += ((on ? pulse : 0) - mat.opacity) * 0.08;
      mat.color.lerp(color.set(STATE_LOOK[state].color), 0.1);
      ring.current.visible = mat.opacity > 0.01;
      ring.current.rotation.z += dt * 0.05;
    }
    if (wave.current) {
      waveT.current = Math.min(1, waveT.current + dt / (reduced ? 0.6 : 1.6));
      const k = waveT.current;
      wave.current.scale.setScalar(1 + k * (reduced ? 0.6 : 2.4));
      (wave.current.material as THREE.MeshBasicMaterial).opacity = (1 - k) * 0.7;
      wave.current.visible = k < 1;
    }
  });
  return (
    <group rotation={[Math.PI / 2, 0, 0]}>
      <mesh ref={ring}>
        <ringGeometry args={[1.62, 1.68, 160]} />
        <meshBasicMaterial transparent opacity={0} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} />
      </mesh>
      <mesh ref={wave} visible={false}>
        <ringGeometry args={[1.2, 1.26, 160]} />
        <meshBasicMaterial color={STATE_LOOK.completed.color} transparent opacity={0} side={THREE.DoubleSide}
          blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} />
      </mesh>
    </group>
  );
}
