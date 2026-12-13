import { useMemo, useRef, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Stars } from "@react-three/drei";
import * as THREE from "three";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Caption } from "./common";
import { systemData } from "./data";
import { engineGauges, type Gauge } from "./layout";

const STATUS_COLOR = { ok: "#34d399", degraded: "#fbbf24", down: "#ff6b6b" } as const;
const levelColor = (v: number) => (v > 0.9 ? "#ff6b6b" : v > 0.75 ? "#fbbf24" : "#9dff6b");

/**
 * System Monitor: the Engine Room. A row of reactor columns filled to the measured CPU, RAM, GPU,
 * VRAM and disk use (empty and "n/a" when a value isn't measured), and a status light per component.
 */
export function EngineRoom({ q }: { q: QualityProfile }) {
  const reduced = useExperience().reducedMotion;
  const { metrics, health } = useSyncExternalStore(systemData.subscribe, systemData.get);
  const gauges = useMemo(() => engineGauges(metrics), [metrics]);
  const comps = health?.components ?? [];
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.4)} factor={2.2} fade speed={reduced ? 0 : 0.2} />
      <gridHelper args={[20, 20, "#3f6b1f", "#1b2a12"]} position={[0, -0.01, 0]} />
      {gauges.map((g, i) => <Column key={g.key} g={g} x={(i - (gauges.length - 1) / 2) * 1.2} reduced={reduced} labels={q.labels} />)}
      {comps.map((c, i) => {
        const x = (i - (comps.length - 1) / 2) * 0.75;
        const color = STATUS_COLOR[c.status] ?? "#94a3b8";
        return (
          <group key={c.name} position={[x, 0.15, 2.2]}>
            <mesh><sphereGeometry args={[0.11, 16, 16]} /><meshBasicMaterial color={color} toneMapped={false} /></mesh>
            {q.labels && <Caption at={[0, -0.32, 0]} color={color}>{c.name}</Caption>}
          </group>
        );
      })}
      {!metrics && <Caption at={[0, 2.6, 0]}>Measuring…</Caption>}
    </>
  );
}

function Column({ g, x, reduced, labels }: { g: Gauge; x: number; reduced: boolean; labels: boolean }) {
  const fill = useRef<THREE.Mesh>(null);
  const shown = useRef(0);
  const H = 2.6;
  useFrame((s, dt) => {
    if (!fill.current) return;
    const target = g.value ?? 0;
    shown.current += (target - shown.current) * (reduced ? 1 : Math.min(1, dt * 3));
    const h = Math.max(0.001, shown.current * H);
    fill.current.scale.y = h;
    fill.current.position.y = h / 2;
    const m = fill.current.material as THREE.MeshBasicMaterial;
    m.opacity = reduced ? 0.85 : 0.75 + Math.sin(s.clock.elapsedTime * (2 + target * 6)) * 0.1;
  });
  const color = g.value == null ? "#475569" : levelColor(g.value);
  return (
    <group position={[x, 0, 0]}>
      <mesh position={[0, H / 2, 0]}>
        <cylinderGeometry args={[0.36, 0.36, H, 24, 1, true]} />
        <meshBasicMaterial color="#9dff6b" wireframe transparent opacity={0.12} />
      </mesh>
      <mesh ref={fill}>
        <cylinderGeometry args={[0.3, 0.3, 1, 24]} />
        <meshBasicMaterial color={color} transparent opacity={0.8} toneMapped={false} />
      </mesh>
      {labels && <Caption at={[0, H + 0.35, 0]} color={color}>{g.label} {g.value == null ? "n/a" : `${Math.round(g.value * 100)}%`}</Caption>}
    </group>
  );
}
