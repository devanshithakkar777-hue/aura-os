import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { STATE_COLORS } from "../lib/agentMeta";
import type { CoreState } from "../lib/types";

const SPIN: Record<CoreState, number> = { idle: 0.15, listening: 0.5, thinking: 1.2, executing: 0.8, speaking: 0.4, error: 0.05 };

/** The orb's pedestal. Ring colour and speed follow AURA's state; the amber arc is real mission progress. */
export function Pedestal({ state, progress, reduced }: { state: CoreState; progress: number | null; reduced: boolean }) {
  const rings = useRef<THREE.Group>(null);
  const arc = useRef<THREE.Mesh>(null);
  const color = useMemo(() => new THREE.Color(STATE_COLORS[state]), [state]);
  const glowMat = useRef<THREE.MeshBasicMaterial>(null);
  const beamMat = useRef<THREE.MeshBasicMaterial>(null);
  useFrame((s, dt) => {
    if (rings.current) rings.current.rotation.y += dt * SPIN[state];
    if (arc.current) arc.current.rotation.z -= dt * 0.4;
    glowMat.current?.color.lerp(color, 0.08);
    if (beamMat.current) {
      beamMat.current.color.lerp(color, 0.08);
      beamMat.current.opacity = 0.07 + Math.sin(s.clock.elapsedTime * 1.5) * 0.02 + (state === "idle" ? 0 : 0.05);
    }
  });
  return (
    <group position={[0, -1.25, 0]}>
      {/* stepped base */}
      <mesh position={[0, -0.32, 0]}>
        <cylinderGeometry args={[2.0, 2.25, 0.28, reduced ? 48 : 96]} />
        <meshStandardMaterial color="#0d0b2e" metalness={0.85} roughness={0.35} />
      </mesh>
      <mesh position={[0, -0.08, 0]}>
        <cylinderGeometry args={[1.55, 1.85, 0.22, reduced ? 48 : 96]} />
        <meshStandardMaterial color="#130f3d" metalness={0.9} roughness={0.25} />
      </mesh>
      <mesh position={[0, 0.06, 0]}>
        <cylinderGeometry args={[1.25, 1.4, 0.08, reduced ? 48 : 96]} />
        <meshStandardMaterial color="#1a1450" metalness={0.9} roughness={0.2} emissive="#3b1d8f" emissiveIntensity={0.6} />
      </mesh>
      {/* glowing rims that spin with state */}
      <group ref={rings} position={[0, 0.11, 0]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1.32, 0.022, 12, 128]} />
          <meshBasicMaterial ref={glowMat} color={STATE_COLORS[state]} toneMapped={false} />
        </mesh>
        <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, -0.19, 0]}>
          <torusGeometry args={[1.86, 0.012, 8, 128]} />
          <meshBasicMaterial color="#a855f7" toneMapped={false} transparent opacity={0.7} />
        </mesh>
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <mesh key={i} position={[Math.cos((i / 6) * Math.PI * 2) * 1.7, -0.19, Math.sin((i / 6) * Math.PI * 2) * 1.7]}>
            <boxGeometry args={[0.12, 0.03, 0.04]} />
            <meshBasicMaterial color="#c4b5fd" toneMapped={false} />
          </mesh>
        ))}
      </group>
      {progress !== null && (
        <mesh ref={arc} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.12, 0]}>
          <ringGeometry args={[1.42, 1.5, 96, 1, 0, Math.max(0.02, progress) * Math.PI * 2]} />
          <meshBasicMaterial color={STATE_COLORS.executing} toneMapped={false} side={THREE.DoubleSide} transparent opacity={0.9} />
        </mesh>
      )}
      {/* light column between pedestal and orb */}
      <mesh position={[0, 0.75, 0]}>
        <cylinderGeometry args={[0.95, 1.25, 1.3, 64, 1, true]} />
        <meshBasicMaterial ref={beamMat} color={STATE_COLORS[state]} transparent opacity={0.08} side={THREE.DoubleSide}
          blending={THREE.AdditiveBlending} depthWrite={false} />
      </mesh>
    </group>
  );
}
