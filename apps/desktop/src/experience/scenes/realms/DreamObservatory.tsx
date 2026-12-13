import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Caption, Label, pointer } from "./common";
import { evolutionData } from "./data";
import { layoutDreams, layoutWeeks, type DreamNode } from "./layout";

const rateColor = (r: number | null) => (r == null ? "#64748b" : r >= 0.8 ? "#34d399" : r >= 0.5 ? "#fbbf24" : "#ff6b6b");

/**
 * Dream Engine: the Dream Observatory. Under a dome, past weeks stand as columns (height = missions
 * completed, colour = success rate); above, AURA's suggestions drift as dreams: pink waiting for you,
 * green accepted, grey dismissed.
 */
export function DreamObservatory({ q }: { q: QualityProfile }) {
  const a = useAura();
  const reduced = useExperience().reducedMotion;
  const { ev, history } = useSyncExternalStore(evolutionData.subscribe, evolutionData.get);
  const weeks = useMemo(() => layoutWeeks(ev), [ev]);
  const dreams = useMemo(() => layoutDreams([...a.suggestions.filter((s) => s.status === "pending"), ...history]), [a.suggestions, history]);
  const maxDone = Math.max(1, ...weeks.map((w) => w.done));
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 1.2)} factor={3} fade speed={reduced ? 0 : 0.3} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.6)} scale={[7, 3, 5]} position={[0, 2.3, 0]} size={2} speed={reduced ? 0.03 : 0.15} color="#e25cff" opacity={0.35} />}
      <mesh position={[0, 0, 0]}>
        <sphereGeometry args={[5, 48, 24, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshBasicMaterial color="#e25cff" wireframe transparent opacity={0.05} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[5, 64]} /><meshBasicMaterial color="#120a24" transparent opacity={0.8} /></mesh>
      {weeks.map((w) => {
        const h = 0.08 + (w.done / maxDone) * 1.6, color = rateColor(w.rate);
        return (
          <group key={w.week} position={w.pos}>
            <mesh position={[0, h / 2, 0]}><boxGeometry args={[0.28, h, 0.28]} /><meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.7} transparent opacity={0.9} /></mesh>
            {q.labels && <Caption at={[0, h + 0.25, 0]} color={color}>{w.week} · {w.done}</Caption>}
          </group>
        );
      })}
      {dreams.map((d) => <Dream key={d.suggestion.id} d={d} reduced={reduced} labels={q.labels} />)}
      {!weeks.length && !dreams.length && <Caption at={[0, 1.4, 0]}>No history yet. Press “Review now” to let AURA dream over your recent work.</Caption>}
    </>
  );
}

function Dream({ d, reduced, labels }: { d: DreamNode; reduced: boolean; labels: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const pending = d.suggestion.status === "pending";
  useFrame((s) => {
    if (!ref.current) return;
    const t = reduced ? 0 : s.clock.elapsedTime;
    ref.current.position.set(d.pos[0], d.pos[1] + Math.sin(t * 0.7 + d.pos[0] * 3) * 0.1, d.pos[2]);
    ref.current.scale.setScalar((hover ? 1.4 : 1) * (pending && !reduced ? 1 + Math.sin(t * 1.5) * 0.12 : 1));
  });
  return (
    <mesh ref={ref}
      onClick={(e) => { e.stopPropagation(); auraEvents.emit("ui.select"); }}
      onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
      onPointerOut={() => { setHover(false); pointer.out(); }}>
      <sphereGeometry args={[pending ? 0.13 : 0.08, 16, 16]} />
      <meshBasicMaterial color={d.color} transparent opacity={pending ? 0.95 : 0.5} toneMapped={false} />
      <Label at={[0, 0.3, 0]} color={d.color} show={labels && hover}>
        <div className="max-w-[240px] truncate text-white">{d.suggestion.title}</div>
        <div style={{ color: d.color }}>{d.suggestion.status} · {d.suggestion.kind}</div>
      </Label>
    </mesh>
  );
}
