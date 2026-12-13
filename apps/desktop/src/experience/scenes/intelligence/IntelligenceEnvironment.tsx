import { useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Line, Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { AGENT_COLORS, AGENT_GLYPH } from "../../../lib/agentMeta";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import type { Vec3 } from "../operations/layout";
import { busyAgents, collaborationEdges, layoutAgents, type AgentNode } from "./layout";

const ORIGIN: Vec3 = [0, 0, 0];
const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

/**
 * Agent Studio: the Intelligence Lab. The orchestrator sits at the centre; specialists form lobes
 * by category. Size = real activity count, links = real handoffs between agents in missions,
 * bright beams = the agents routed on the latest chat turn, pulsing = doing mission work now.
 */
export function IntelligenceEnvironment({ q }: { q: QualityProfile }) {
  const aura = useAura();
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const nodes = useMemo(() => layoutAgents(aura.agents), [aura.agents]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const edges = useMemo(() => collaborationEdges(aura.missions).filter((e) => byId.has(e.a) && byId.has(e.b)).slice(0, 40), [aura.missions, byId]);
  const maxW = edges[0]?.weight ?? 1;
  const busy = useMemo(() => busyAgents(aura.missions), [aura.missions]);
  const routed = useMemo(() => new Set([aura.route?.primary, ...(aura.route?.supporting ?? [])].filter(Boolean) as string[]), [aura.route]);
  const lobes = useMemo(() => {
    const acc = new Map<string, { sum: THREE.Vector3; n: number }>();
    for (const n of nodes) {
      const e = acc.get(n.category) ?? { sum: new THREE.Vector3(), n: 0 };
      e.sum.add(new THREE.Vector3(...n.pos)); e.n += 1; acc.set(n.category, e);
    }
    return [...acc.entries()].map(([cat, e]) => ({ cat, pos: e.sum.divideScalar(e.n).toArray() as Vec3 }));
  }, [nodes]);
  const pick = (id: string) => { if (id !== aura.selectedAgent) auraEvents.emit("ui.select"); aura.setSelectedAgent(id); };

  return (
    <>
      <Stars radius={60} depth={40} count={q.stars} factor={3} fade speed={reduced ? 0 : 0.5} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.8)} scale={[16, 8, 16]} size={1.8} speed={reduced ? 0.04 : 0.25} color="#a77bff" opacity={0.4} />}
      <Orchestrator color={xp.look.color} reduced={reduced} thinking={xp.visual === "thinking" || xp.visual === "planning"} />
      {/* every specialist is reachable from the orchestrator */}
      {nodes.map((n) => (
        <Line key={`o-${n.id}`} points={[ORIGIN, n.pos]} color={routed.has(n.id) ? AGENT_COLORS[n.id] : "#3b2f7a"} transparent
          opacity={routed.has(n.id) ? 0.9 : 0.16} lineWidth={routed.has(n.id) ? 2.2 : 0.8} />
      ))}
      {/* real collaboration history */}
      {edges.map((e) => (
        <Line key={`${e.a}|${e.b}`} points={[byId.get(e.a)!.pos, byId.get(e.b)!.pos]} color="#7cf3ff" transparent
          opacity={0.15 + 0.5 * (e.weight / maxW)} lineWidth={0.8 + 1.6 * (e.weight / maxW)} dashed dashSize={0.1} gapSize={0.07} />
      ))}
      {!reduced && [...routed].map((id) => byId.get(id) && <Beam key={`b-${id}`} to={byId.get(id)!.pos} color={AGENT_COLORS[id]} />)}
      {nodes.map((n) => (
        <AgentBody key={n.id} n={n} selected={aura.selectedAgent === n.id} busy={busy.has(n.id)} routed={routed.has(n.id)}
          reduced={reduced} labels={q.labels} onPick={pick} />
      ))}
      {q.labels && lobes.map((l) => (
        <Html key={l.cat} center position={[l.pos[0] * 1.25, l.pos[1] * 1.25 + 0.75, l.pos[2]]} distanceFactor={13} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
          <div className="lobe-label">{l.cat}</div>
        </Html>
      ))}
      {!nodes.length && (
        <Html center position={[0, 1.4, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label">Loading agents…</div>
        </Html>
      )}
    </>
  );
}

function Orchestrator({ color, reduced, thinking }: { color: string; reduced: boolean; thinking: boolean }) {
  const knot = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => {
    if (!knot.current || reduced) return;
    knot.current.rotation.y += dt * (thinking ? 1.1 : 0.25);
    knot.current.rotation.x += dt * 0.08;
  });
  return (
    <group>
      <mesh ref={knot}>
        <torusKnotGeometry args={[0.42, 0.09, 160, 16, 2, 3]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={1.1} metalness={0.3} roughness={0.25} />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.85, 32, 32]} />
        <meshBasicMaterial color="#a77bff" transparent opacity={0.06} depthWrite={false} />
      </mesh>
      <pointLight color={color} intensity={2} distance={10} />
      <Html center position={[0, -0.95, 0]} distanceFactor={12} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
        <div className="lobe-label">Orchestrator</div>
      </Html>
    </group>
  );
}

function Shape({ kind, size }: { kind: number; size: number }) {
  switch (kind) {
    case 1: return <octahedronGeometry args={[size, 0]} />;
    case 2: return <dodecahedronGeometry args={[size, 0]} />;
    case 3: return <boxGeometry args={[size * 1.3, size * 1.3, size * 1.3]} />;
    case 4: return <tetrahedronGeometry args={[size * 1.2, 0]} />;
    default: return <icosahedronGeometry args={[size, 0]} />;
  }
}

function AgentBody({ n, selected, busy, routed, reduced, labels, onPick }: {
  n: AgentNode; selected: boolean; busy: boolean; routed: boolean; reduced: boolean; labels: boolean; onPick: (id: string) => void;
}) {
  const ref = useRef<THREE.Group>(null);
  const ring = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const color = AGENT_COLORS[n.id] ?? "#a5b4fc";
  useFrame((s, dt) => {
    const t = s.clock.elapsedTime;
    if (ref.current) {
      if (!reduced) ref.current.rotation.y += dt * (busy ? 1.4 : 0.3);
      const pulse = busy && !reduced ? 1 + Math.sin(t * 3.2) * 0.12 : 1;
      ref.current.scale.setScalar((hover ? 1.3 : selected ? 1.18 : 1) * pulse);
    }
    if (ring.current && !reduced) ring.current.rotation.z += dt * 1.5;
  });
  return (
    <group position={n.pos}>
      <group ref={ref}
        onClick={(e) => { e.stopPropagation(); onPick(n.id); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        <mesh>
          <Shape kind={n.shape} size={n.size} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={busy || routed ? 1.5 : 0.7} flatShading roughness={0.3} />
        </mesh>
        <mesh visible={false}><sphereGeometry args={[n.size * 1.8, 8, 8]} /></mesh>
      </group>
      {(busy || selected) && (
        <mesh ref={ring} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[n.size * 1.9, 0.01, 4, 64, selected && !busy ? Math.PI * 2 : Math.PI * 1.4]} />
          <meshBasicMaterial color={selected ? "#ffffff" : color} transparent opacity={0.75} toneMapped={false} />
        </mesh>
      )}
      {labels && (hover || selected || busy || routed) && (
        <Html center position={[0, n.size + 0.38, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: color }}>
            <div className="text-white">{AGENT_GLYPH[n.id]} {n.agent.name.replace(" Agent", "")}</div>
            <div style={{ color }}>{busy ? "working on a mission" : routed ? "routed on the last turn" : `${n.agent.activity_count} actions`}</div>
          </div>
        </Html>
      )}
    </group>
  );
}

/** A packet that travels from the orchestrator to an agent routed on the latest turn. */
function Beam({ to, color }: { to: Vec3; color: string }) {
  const ref = useRef<THREE.Mesh>(null);
  const v = useMemo(() => new THREE.Vector3(...to), [to]);
  useFrame((s) => { if (ref.current) ref.current.position.copy(v).multiplyScalar((s.clock.elapsedTime * 0.6) % 1); });
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.05, 10, 10]} />
      <meshBasicMaterial color={color} toneMapped={false} />
    </mesh>
  );
}
