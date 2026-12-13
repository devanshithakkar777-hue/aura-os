import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Empty, Label, pointer } from "./common";
import { memoryData } from "./data";
import { layoutMemories, type MemoryNode } from "./layout";

/** Memory: the Memory Archive. Every stored memory is a shard on a rising helix, newest nearest; expired ones are grey. */
export function MemoryArchive({ q }: { q: QualityProfile }) {
  const reduced = useExperience().reducedMotion;
  const items = useSyncExternalStore(memoryData.subscribe, memoryData.get);
  const nodes = useMemo(() => layoutMemories(items, new Date().toISOString()), [items]);
  const spin = useRef<THREE.Group>(null);
  useFrame((_, dt) => { if (spin.current && !reduced) spin.current.rotation.y += dt * 0.05; });
  const top = nodes.length ? nodes[nodes.length - 1].pos[1] : 0;
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.7)} factor={2.6} fade speed={reduced ? 0 : 0.2} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.5)} scale={[5, Math.max(3, top + 2), 5]} position={[0, top / 2, 0]} size={1.6} speed={reduced ? 0.03 : 0.15} color="#c69bff" opacity={0.35} />}
      <mesh position={[0, top / 2 - 0.4, 0]}>
        <cylinderGeometry args={[0.05, 0.05, Math.max(1, top + 1.2), 8]} />
        <meshBasicMaterial color="#c69bff" transparent opacity={0.35} toneMapped={false} />
      </mesh>
      <group ref={spin}>{nodes.map((n) => <Shard key={n.memory.id} n={n} labels={q.labels} />)}</group>
      {!nodes.length && <Empty>No memories stored yet.</Empty>}
    </>
  );
}

function Shard({ n, labels }: { n: MemoryNode; labels: boolean }) {
  const [hover, setHover] = useState(false);
  const color = n.expired ? "#4b5563" : n.hue;
  return (
    <group position={n.pos}
      onClick={(e) => { e.stopPropagation(); auraEvents.emit("ui.select"); }}
      onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
      onPointerOut={() => { setHover(false); pointer.out(); }}>
      <mesh rotation={[0.3, n.pos[1], 0.2]} scale={hover ? 1.5 : 1}>
        <tetrahedronGeometry args={[0.11, 0]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={n.expired ? 0.05 : 0.9} flatShading transparent opacity={n.expired ? 0.4 : 0.95} />
      </mesh>
      <Label at={[0, 0.3, 0]} color={color} show={labels && hover}>
        <div className="max-w-[240px] truncate text-white">{n.memory.content}</div>
        <div style={{ color }}>{n.memory.kind} · {n.memory.namespace}{n.expired ? " · expired" : ""}</div>
      </Label>
    </group>
  );
}
