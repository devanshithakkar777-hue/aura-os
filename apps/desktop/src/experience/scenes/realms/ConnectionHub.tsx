import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Line, Stars } from "@react-three/drei";
import * as THREE from "three";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import type { Vec3 } from "../operations/layout";
import { Caption, Empty, Label, pointer } from "./common";
import { connectorData } from "./data";
import { layoutConnectors, type SpokeNode } from "./layout";

const HUB: Vec3 = [0, 0.4, 0];

/** Integrations: the Connection Hub. AURA in the middle; each account is a port. Connected ports are lit and linked by a live beam. */
export function ConnectionHub({ q }: { q: QualityProfile }) {
  const reduced = useExperience().reducedMotion;
  const list = useSyncExternalStore(connectorData.subscribe, connectorData.get);
  const spokes = useMemo(() => layoutConnectors(list), [list]);
  const ring = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => { if (ring.current && !reduced) ring.current.rotation.z += dt * 0.3; });
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.6)} factor={2.4} fade speed={reduced ? 0 : 0.2} />
      <group position={HUB}>
        <mesh><octahedronGeometry args={[0.45, 0]} /><meshStandardMaterial color="#6bd0ff" emissive="#6bd0ff" emissiveIntensity={1} flatShading /></mesh>
        <mesh ref={ring} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.8, 0.012, 6, 96, Math.PI * 1.5]} /><meshBasicMaterial color="#6bd0ff" toneMapped={false} /></mesh>
        <pointLight color="#6bd0ff" intensity={1.6} distance={8} />
      </group>
      {spokes.map((s) => <Port key={s.connector.id} s={s} reduced={reduced} labels={q.labels} />)}
      {!spokes.length && <Empty>Loading connections…</Empty>}
    </>
  );
}

function Port({ s, reduced, labels }: { s: SpokeNode; reduced: boolean; labels: boolean }) {
  const pulse = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const c = s.connector;
  const color = c.connected ? "#34d399" : "#64748b";
  const curve = useMemo(() => new THREE.LineCurve3(new THREE.Vector3(...HUB), new THREE.Vector3(...s.pos)), [s.pos]);
  useFrame((st) => { if (pulse.current && c.connected && !reduced) pulse.current.position.copy(curve.getPointAt((st.clock.elapsedTime * 0.5) % 1)); });
  return (
    <group>
      <Line points={[HUB, s.pos]} color={color} lineWidth={c.connected ? 2 : 1} transparent opacity={c.connected ? 0.85 : 0.3} dashed={!c.connected} dashSize={0.12} gapSize={0.1} />
      {c.connected && !reduced && <mesh ref={pulse}><sphereGeometry args={[0.05, 10, 10]} /><meshBasicMaterial color="#ffffff" toneMapped={false} /></mesh>}
      <group position={s.pos}
        onClick={(e) => { e.stopPropagation(); auraEvents.emit("ui.select"); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        <mesh rotation={[Math.PI / 2, 0, 0]} scale={hover ? 1.2 : 1}>
          <torusGeometry args={[0.32, 0.06, 10, 32]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={c.connected ? 1 : 0.15} />
        </mesh>
        {labels && <Caption at={[0, 0.55, 0]} color={color}>{c.label} · {c.connected ? "connected" : "not connected"}</Caption>}
        <Label at={[0, 0.95, 0]} color={color} show={labels && hover}><div className="max-w-[240px] whitespace-normal text-slate-200">{c.note || c.tools.join(", ")}</div></Label>
      </group>
    </group>
  );
}
