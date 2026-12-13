import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { layoutSkills, skillData, skillSelection, type SkillNode } from "./layout";

const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

/**
 * Skill Forge: the Creation Chamber. The forge glows in the middle; every saved skill is a crystal on
 * a ring of pedestals. Facets grow with the plan's steps, stacked rings are its versions, colour is
 * its real success rate (clear = never run). Completed missions that could become skills float as
 * raw ore above the forge.
 */
export function ForgeEnvironment({ q }: { q: QualityProfile }) {
  const aura = useAura();
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const skills = useSyncExternalStore(skillData.subscribe, skillData.get);
  const selected = useSyncExternalStore(skillSelection.subscribe, skillSelection.get);
  const nodes = useMemo(() => layoutSkills(skills), [skills]);
  const ore = useMemo(() => aura.missions.filter((m) => m.status === "completed" && !skills.some((s) => s.source_mission_id === m.id)).length, [aura.missions, skills]);
  const running = useMemo(() => new Set(aura.missions.filter((m) => m.skill_id && ["planning", "running", "awaiting_approval"].includes(m.status)).map((m) => m.skill_id!)), [aura.missions]);
  const pick = (id: string) => { auraEvents.emit("ui.select"); skillSelection.set(selected === id ? null : id); };

  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.6)} factor={2.6} fade speed={reduced ? 0 : 0.3} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.6)} scale={[3, 4, 3]} position={[0, 1.4, 0]} size={2.6} speed={reduced ? 0.05 : 0.6} color="#ff9b6b" opacity={0.6} />}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <ringGeometry args={[1.9, 4.2, 64]} />
        <meshStandardMaterial color="#1c1236" emissive="#ff9b6b" emissiveIntensity={0.04} metalness={0.5} roughness={0.6} transparent opacity={0.85} />
      </mesh>
      <Forge reduced={reduced} hot={running.size > 0} />
      {Array.from({ length: Math.min(ore, 8) }, (_, i) => <Ore key={i} i={i} reduced={reduced} />)}
      {nodes.map((n) => (
        <Crystal key={n.id} n={n} selected={selected === n.id} running={running.has(n.id)} reduced={reduced} labels={q.labels} onPick={pick} />
      ))}
      {q.labels && ore > 0 && (
        <Html center position={[0, 2.6, 0]} distanceFactor={12} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
          <div className="lobe-label" style={{ color: "#ffb38a" }}>{ore} completed mission{ore === 1 ? "" : "s"} ready to forge</div>
        </Html>
      )}
      {!nodes.length && (
        <Html center position={[0, 2.1, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label text-center">No skills forged yet.<br />Save a completed mission, or record one.</div>
        </Html>
      )}
    </>
  );
}

function Forge({ reduced, hot }: { reduced: boolean; hot: boolean }) {
  const core = useRef<THREE.Mesh>(null);
  const light = useRef<THREE.PointLight>(null);
  useFrame((s) => {
    const t = s.clock.elapsedTime;
    const flicker = reduced ? 1 : 1 + Math.sin(t * 7) * 0.06 + Math.sin(t * 13.3) * 0.04;
    if (core.current) core.current.scale.setScalar((hot ? 1.15 : 1) * flicker);
    if (light.current) light.current.intensity = (hot ? 3.2 : 2) * flicker;
  });
  return (
    <group>
      <mesh position={[0, 0.25, 0]}>
        <cylinderGeometry args={[0.7, 0.9, 0.4, 8]} />
        <meshStandardMaterial color="#3a2450" emissive="#ff8a4c" emissiveIntensity={0.12} metalness={0.6} roughness={0.35} />
      </mesh>
      <mesh ref={core} position={[0, 0.62, 0]}>
        <sphereGeometry args={[0.32, 24, 24]} />
        <meshBasicMaterial color={hot ? "#ffb45e" : "#ff8a4c"} toneMapped={false} />
      </mesh>
      <pointLight ref={light} position={[0, 1, 0]} color="#ff9b6b" distance={9} />
    </group>
  );
}

function Ore({ i, reduced }: { i: number; reduced: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  const a = i * 2.399963;
  useFrame((s) => {
    if (!ref.current) return;
    const t = reduced ? 0 : s.clock.elapsedTime;
    ref.current.position.set(Math.cos(a + t * 0.3) * 0.75, 1.5 + Math.sin(t * 0.9 + i) * 0.12 + (i % 3) * 0.22, Math.sin(a + t * 0.3) * 0.75);
    ref.current.rotation.set(t * 0.4 + i, t * 0.6, 0);
  });
  return (
    <mesh ref={ref}>
      <dodecahedronGeometry args={[0.1, 0]} />
      <meshStandardMaterial color="#8a6b5a" emissive="#ff8a4c" emissiveIntensity={0.35} flatShading roughness={0.9} />
    </mesh>
  );
}

function Crystal({ n, selected, running, reduced, labels, onPick }: {
  n: SkillNode; selected: boolean; running: boolean; reduced: boolean; labels: boolean; onPick: (id: string) => void;
}) {
  const ref = useRef<THREE.Group>(null);
  const [hover, setHover] = useState(false);
  const s = n.skill;
  const detail = Math.min(3, Math.floor(n.steps / 3));
  useFrame((st, dt) => {
    if (!ref.current) return;
    if (!reduced) ref.current.rotation.y += dt * (running ? 1.6 : 0.35);
    const pulse = running && !reduced ? 1 + Math.sin(st.clock.elapsedTime * 4) * 0.08 : 1;
    ref.current.scale.setScalar((hover ? 1.2 : selected ? 1.12 : 1) * pulse);
  });
  return (
    <group position={n.pos}>
      {/* pedestal */}
      <mesh position={[0, 0.08, 0]}>
        <cylinderGeometry args={[0.32, 0.38, 0.16, 6]} />
        <meshStandardMaterial color="#2c2450" emissive={n.color} emissiveIntensity={0.15} metalness={0.6} roughness={0.4} />
      </mesh>
      {/* one ring per version */}
      {Array.from({ length: Math.min(s.version, 6) }, (_, v) => (
        <mesh key={v} position={[0, 0.2 + v * 0.05, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.3, 0.008, 4, 32]} />
          <meshBasicMaterial color={n.color} transparent opacity={0.6} toneMapped={false} />
        </mesh>
      ))}
      <group ref={ref} position={[0, 0.3 + n.height / 2 + Math.min(s.version, 6) * 0.05, 0]}
        onClick={(e) => { e.stopPropagation(); onPick(n.id); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        <mesh scale={[0.95, n.height / 0.3, 0.95]}>
          <octahedronGeometry args={[0.21, detail]} />
          {n.success === null
            ? <meshStandardMaterial color={n.color} emissive={n.color} emissiveIntensity={0.25} transparent opacity={0.55} flatShading roughness={0.05} metalness={0.1} />
            : <meshStandardMaterial color={n.color} emissive={n.color} emissiveIntensity={0.4 + n.success * 1.1} flatShading roughness={0.2} metalness={0.2} />}
        </mesh>
        <mesh visible={false}><sphereGeometry args={[0.4, 8, 8]} /></mesh>
      </group>
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.17, 0]}>
          <ringGeometry args={[0.44, 0.47, 48]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.7} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      )}
      {labels && (hover || selected || running) && (
        <Html center position={[0, 0.65 + n.height, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: n.color }}>
            <div className="max-w-[200px] truncate text-white">{s.name} <span className="text-slate-400">v{s.version}</span></div>
            <div style={{ color: n.color }}>{running ? "running now" : s.runs ? `${s.runs} runs · ${Math.round((n.success ?? 0) * 100)}% completed` : "not run yet"} · {n.steps} steps</div>
          </div>
        </Html>
      )}
    </group>
  );
}
