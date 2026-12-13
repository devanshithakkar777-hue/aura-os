import { useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import type { Mission } from "../../../lib/types";

const STATUS_COLOR: Record<string, string> = {
  running: "#ffc857", planning: "#7c9cff", awaiting_approval: "#e25cff", paused: "#94a3b8",
};
const STATUS_LABEL: Record<string, string> = {
  running: "running", planning: "planning", awaiting_approval: "needs your approval", paused: "paused",
};
const MAX = 6;

/**
 * Live mission indicators: each active mission is a satellite on its own tilted orbit. The lit arc
 * is the mission's real progress; colour is its real status. Click a satellite to open the mission.
 */
export function MissionOrbits({ missions, reduced, onOpen }: { missions: Mission[]; reduced: boolean; onOpen: (id: string) => void }) {
  const shown = missions.slice(0, MAX);
  return (
    <group>
      {shown.map((m, i) => <Orbit key={m.id} m={m} i={i} reduced={reduced} onOpen={onOpen} />)}
    </group>
  );
}

function Orbit({ m, i, reduced, onOpen }: { m: Mission; i: number; reduced: boolean; onOpen: (id: string) => void }) {
  const group = useRef<THREE.Group>(null);
  const sat = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const color = STATUS_COLOR[m.status] ?? "#94a3b8";
  const radius = 1.85 + i * 0.16;
  const tilt = useMemo(() => new THREE.Euler(Math.PI / 2 + (i % 2 ? 0.42 : -0.32) + i * 0.08, 0, i * 0.7), [i]);
  const progress = Math.max(0.02, Math.min(1, m.progress));
  const arc = progress * Math.PI * 2;
  const moving = m.status === "running" || m.status === "planning";
  useFrame((s, dt) => {
    if (group.current && moving) group.current.rotation.z += dt * (reduced ? 0.03 : 0.12);
    if (sat.current) {
      const pulse = m.status === "awaiting_approval" && !reduced ? 1 + Math.sin(s.clock.elapsedTime * 1.4) * 0.25 : 1;
      sat.current.scale.setScalar((hover ? 1.6 : 1) * pulse);
    }
  });
  return (
    <group rotation={tilt}>
      <group ref={group}>
        <mesh>
          <torusGeometry args={[radius, 0.004, 4, 160]} />
          <meshBasicMaterial color={color} transparent opacity={0.16} depthWrite={false} toneMapped={false} />
        </mesh>
        <mesh>
          <torusGeometry args={[radius, 0.011, 6, 160, arc]} />
          <meshBasicMaterial color={color} transparent opacity={0.85} depthWrite={false} toneMapped={false} />
        </mesh>
        <mesh ref={sat} position={[Math.cos(arc) * radius, Math.sin(arc) * radius, 0]}
          onClick={(e) => { e.stopPropagation(); onOpen(m.id); }}
          onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
          onPointerOut={() => { setHover(false); document.body.style.cursor = ""; }}>
          <sphereGeometry args={[0.055, 16, 16]} />
          <meshBasicMaterial color={color} toneMapped={false} />
          {hover && (
            <Html center position={[0, 0.22, 0]} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
              <div className="orbit-label" style={{ borderColor: color }}>
                <div className="truncate text-white">{m.title}</div>
                <div style={{ color }}>{STATUS_LABEL[m.status] ?? m.status} · {Math.round(m.progress * 100)}%</div>
              </div>
            </Html>
          )}
        </mesh>
      </group>
    </group>
  );
}
