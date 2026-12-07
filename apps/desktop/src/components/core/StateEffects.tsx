import { useMemo, useRef, type MutableRefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { STATE_COLORS } from "../../lib/agentMeta";
import type { CoreState } from "../../lib/types";

/** Listening: sound-wave rings expanding outward, driven by the microphone level. */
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
  });
  return (
    <group ref={rings} rotation={[Math.PI / 2, 0, 0]}>
      {[0, 1, 2].map((i) => (
        <mesh key={i}>
          <ringGeometry args={[0.98, 1.0, 96]} />
          <meshBasicMaterial color={STATE_COLORS.listening} transparent opacity={0} side={THREE.DoubleSide}
            blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
      ))}
    </group>
  );
}

/** Thinking: neural particles orbiting the core; they speed up and brighten while AURA thinks. */
export function NeuralParticles({ state, count }: { state: CoreState; count: number }) {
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
  useFrame((_, dt) => {
    if (!points.current) return;
    const fast = state === "thinking" ? 1.4 : state === "executing" ? 0.9 : 0.12;
    points.current.rotation.y += dt * fast;
    points.current.rotation.z += dt * fast * 0.3;
    const mat = points.current.material as THREE.PointsMaterial;
    const target = state === "thinking" ? 0.95 : 0.35;
    mat.opacity += (target - mat.opacity) * 0.08;
    mat.color.lerp(new THREE.Color(state === "thinking" ? STATE_COLORS.thinking : STATE_COLORS.idle), 0.05);
  });
  return (
    <points ref={points} geometry={geo}>
      <pointsMaterial size={0.035} transparent opacity={0.35} color={STATE_COLORS.idle}
        blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
  );
}

/** Executing: bands of energy flowing around the sphere. */
export function EnergyFlow({ active }: { active: boolean }) {
  const group = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (!group.current) return;
    group.current.children.forEach((c, i) => {
      c.rotation.z += dt * (1.5 + i * 0.6) * (i % 2 ? -1 : 1);
      const mat = (c as THREE.Mesh).material as THREE.MeshBasicMaterial;
      mat.opacity += ((active ? 0.8 : 0) - mat.opacity) * 0.1;
    });
  });
  return (
    <group ref={group}>
      {[0, 1, 2].map((i) => (
        <mesh key={i} rotation={[Math.PI / 2 + i * 0.7, i * 0.9, 0]}>
          <torusGeometry args={[1.45 + i * 0.12, 0.012, 8, 160, Math.PI * 1.2]} />
          <meshBasicMaterial color={STATE_COLORS.executing} transparent opacity={0}
            blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
      ))}
    </group>
  );
}
