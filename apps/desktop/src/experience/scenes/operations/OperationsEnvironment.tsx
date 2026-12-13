import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Html, Line, Sparkles, Stars } from "@react-three/drei";
import gsap from "gsap";
import * as THREE from "three";
import { AGENT_COLORS } from "../../../lib/agentMeta";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { sceneSelection } from "../selection";
import { fitScale, layoutMissions, layoutSteps, pathProgress, type MissionNode, type StepNode, type Vec3 } from "./layout";

const STATUS_LABEL: Record<string, string> = {
  planning: "planning", running: "running", awaiting_approval: "needs your approval", paused: "paused", completed: "completed",
  partial: "partly done", blocked: "blocked", failed: "failed", cancelled: "cancelled",
};
const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

/**
 * Mission Control: the Operations Universe. Every mission is a body on one spiral (active ones
 * nearest the centre, older ones further out). The selected mission unfolds its real execution
 * path: steps in order, approval gates, verification, the agents doing the work, artifacts and
 * the receipt. Nothing here is decorative data; an empty universe means no missions yet.
 */
export function OperationsEnvironment({ q }: { q: QualityProfile }) {
  const aura = useAura();
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const nodes = useMemo(() => layoutMissions(aura.missions), [aura.missions]);
  const selectedId = aura.focusMission ?? nodes[0]?.id ?? null;
  const selected = nodes.find((n) => n.id === selectedId) ?? null;
  const spiral = useMemo(() => nodes.map((n) => n.pos), [nodes]);
  const scale = useMemo(() => fitScale(nodes), [nodes]);
  const pick = (id: string) => { if (id !== aura.focusMission) auraEvents.emit("ui.select"); aura.setFocusMission(id); sceneSelection.setStep(null); };

  return (
    <>
      <Stars radius={70} depth={45} count={q.stars} factor={3} fade speed={reduced ? 0 : 0.4} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.7)} scale={[26, 6, 26]} size={1.6} speed={reduced ? 0.04 : 0.2} color="#ffc857" opacity={0.35} />}
      <polarGridHelper args={[16, 12, 8, 64, "#2a2266", "#17123f"]} position={[0, -1.6, 0]} />
      <Nexus state={xp.look.color} reduced={reduced} count={nodes.filter((n) => n.active).length} />
      <group scale={scale}>
      {spiral.length > 1 && <Line points={[[0, 0, 0], ...spiral]} color="#5b4bd6" lineWidth={1} transparent opacity={0.18} />}
      {nodes.map((n) => (
        <MissionBody key={n.id} n={n} selected={n.id === selectedId} reduced={reduced} labels={q.labels} onPick={pick} />
      ))}
      {selected && <ExecutionPath key={selected.id} node={selected} reduced={reduced} labels={q.labels} />}
      </group>
      {selected && <FocusFollow pos={selected.pos.map((v) => v * scale) as Vec3} reduced={reduced} />}
      {!nodes.length && (
        <Html center position={[0, 1.4, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label text-center">No missions yet.<br />Start one with “New mission”.</div>
        </Html>
      )}
    </>
  );
}

/** The centre of operations: a small echo of the Core in its current state, so it reads as one universe. */
function Nexus({ state, reduced, count }: { state: string; reduced: boolean; count: number }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => { if (ref.current && !reduced) { ref.current.rotation.y += dt * (0.2 + count * 0.15); ref.current.rotation.x += dt * 0.07; } });
  return (
    <group>
      <mesh ref={ref}>
        <icosahedronGeometry args={[0.42, 1]} />
        <meshBasicMaterial color={state} wireframe transparent opacity={0.55} toneMapped={false} />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.18, 24, 24]} />
        <meshBasicMaterial color={state} toneMapped={false} />
      </mesh>
      <pointLight color={state} intensity={1.4} distance={8} />
    </group>
  );
}

function MissionBody({ n, selected, reduced, labels, onPick }: {
  n: MissionNode; selected: boolean; reduced: boolean; labels: boolean; onPick: (id: string) => void;
}) {
  const m = n.mission;
  const body = useRef<THREE.Mesh>(null);
  const ring = useRef<THREE.Group>(null);
  const [hover, setHover] = useState(false);
  const progress = Math.max(0.02, Math.min(1, m.progress));
  const moving = m.status === "running" || m.status === "planning";
  const gate = m.status === "awaiting_approval";
  const ended = !n.active;
  useFrame((s, dt) => {
    const t = s.clock.elapsedTime;
    if (ring.current && moving && !reduced) ring.current.rotation.z += dt * 0.5;
    if (body.current) {
      const pulse = gate && !reduced ? 1 + Math.sin(t * 1.6) * 0.18 : moving && !reduced ? 1 + Math.sin(t * 3) * 0.05 : 1;
      body.current.scale.setScalar((hover ? 1.35 : selected ? 1.15 : 1) * pulse);
    }
  });
  const showLabel = labels && (hover || selected || n.active);
  return (
    <group position={n.pos}>
      <mesh ref={body}
        onClick={(e) => { e.stopPropagation(); onPick(n.id); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        <sphereGeometry args={[n.size, 24, 24]} />
        <meshStandardMaterial color={n.color} emissive={n.color} emissiveIntensity={ended ? 0.35 : 1.3} roughness={0.35}
          transparent opacity={ended && !selected ? 0.75 : 1} />
      </mesh>
      {/* progress ring: the lit arc is the mission's real progress */}
      <group rotation={[Math.PI / 2, 0, 0]}>
        <group ref={ring}>
          <mesh>
            <torusGeometry args={[n.size * 1.9, 0.006, 4, 96]} />
            <meshBasicMaterial color={n.color} transparent opacity={0.18} depthWrite={false} toneMapped={false} />
          </mesh>
          <mesh>
            <torusGeometry args={[n.size * 1.9, 0.016, 6, 96, progress * Math.PI * 2]} />
            <meshBasicMaterial color={n.color} transparent opacity={ended ? 0.5 : 0.95} depthWrite={false} toneMapped={false} />
          </mesh>
        </group>
      </group>
      {selected && (
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <ringGeometry args={[n.size * 2.5, n.size * 2.62, 64]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.5} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
        </mesh>
      )}
      {showLabel && (
        <Html center position={[0, n.size + 0.42, 0]} distanceFactor={12} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: n.color }}>
            <div className="max-w-[220px] truncate text-white">{m.title}</div>
            <div style={{ color: n.color }}>{STATUS_LABEL[m.status] ?? m.status} · {Math.round(m.progress * 100)}% · {m.steps.length} steps</div>
          </div>
        </Html>
      )}
    </group>
  );
}

/** The selected mission's real plan, laid out as a path you can follow and click. */
function ExecutionPath({ node, reduced, labels }: { node: MissionNode; reduced: boolean; labels: boolean }) {
  const m = node.mission;
  const steps = useMemo(() => layoutSteps(node.pos, [...m.steps].sort((a, b) => a.idx - b.idx)), [node.pos, m.steps]);
  const selectedStep = useSyncExternalStore(sceneSelection.subscribe, sceneSelection.getStep);
  const points = useMemo<Vec3[]>(() => [node.pos, ...steps.map((s) => s.pos)], [node.pos, steps]);
  const done = pathProgress(m.steps);
  const litCount = Math.round(done * steps.length);
  const lit = points.slice(0, litCount + 1);
  const receipt = (m.receipt as { duration_seconds?: number } | null)?.duration_seconds !== undefined;
  const end = steps.length ? steps[steps.length - 1].pos : node.pos;
  return (
    <group>
      {points.length > 1 && <Line points={points} color="#5b6b9a" lineWidth={1.2} transparent opacity={0.45} dashed dashSize={0.12} gapSize={0.08} />}
      {lit.length > 1 && <Line points={lit} color="#4cc9ff" lineWidth={2.4} transparent opacity={0.95} />}
      {m.status === "running" && !reduced && lit.length > 1 && <FlowPulse points={lit} />}
      {steps.map((s) => <StepBody key={s.step.id} s={s} selected={selectedStep === s.step.id} reduced={reduced} labels={labels} />)}
      {receipt && (
        <group position={[end[0], end[1] + 0.75, end[2]]}>
          <mesh rotation={[0, Math.PI / 4, 0]}>
            <octahedronGeometry args={[0.2, 0]} />
            <meshStandardMaterial color={node.color} emissive={node.color} emissiveIntensity={1.4} metalness={0.4} roughness={0.2} />
          </mesh>
          {labels && (
            <Html center position={[0, 0.38, 0]} distanceFactor={12} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
              <div className="orbit-label" style={{ borderColor: node.color }}>Receipt · {m.status}</div>
            </Html>
          )}
        </group>
      )}
    </group>
  );
}

function StepBody({ s, selected, reduced, labels }: { s: StepNode; selected: boolean; reduced: boolean; labels: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const sat = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const st = s.step.status;
  const live = st === "running" || st === "waiting";
  const agentColor = AGENT_COLORS[s.step.agent_id] ?? "#a5b4fc";
  useFrame((state, dt) => {
    const t = state.clock.elapsedTime;
    if (ref.current) {
      if (!reduced) ref.current.rotation.y += dt * (live ? 1.2 : 0.25);
      const pulse = live && !reduced ? 1 + Math.sin(t * (st === "waiting" ? 1.6 : 4)) * 0.15 : 1;
      ref.current.scale.setScalar((hover || selected ? 1.4 : 1) * pulse);
    }
    if (sat.current && !reduced && live) {
      sat.current.position.set(Math.cos(t * 2.2) * 0.3, 0.05, Math.sin(t * 2.2) * 0.3);
    }
  });
  const click = () => { auraEvents.emit("ui.select"); sceneSelection.setStep(selected ? null : s.step.id); };
  return (
    <group position={s.pos}>
      <group ref={ref}
        onClick={(e) => { e.stopPropagation(); click(); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        {s.gate ? (
          <mesh rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[0.16, 0.035, 8, 32]} />
            <meshBasicMaterial color={st === "pending" ? "#7a4d8f" : "#e25cff"} toneMapped={false} />
          </mesh>
        ) : s.verify ? (
          <mesh scale={[0.8, 1.25, 0.8]}>
            <octahedronGeometry args={[0.15, 0]} />
            <meshStandardMaterial color={s.color} emissive={s.color} emissiveIntensity={st === "pending" ? 0.2 : 1.2} />
          </mesh>
        ) : (
          <mesh>
            <icosahedronGeometry args={[0.12, 0]} />
            <meshStandardMaterial color={s.color} emissive={s.color} emissiveIntensity={st === "pending" ? 0.15 : 1.1} flatShading />
          </mesh>
        )}
        {/* invisible, larger hit target */}
        <mesh visible={false}><sphereGeometry args={[0.28, 8, 8]} /></mesh>
      </group>
      {/* the agent doing (or who did) this step */}
      <mesh ref={sat} position={[0.3, 0.05, 0]}>
        <sphereGeometry args={[0.045, 12, 12]} />
        <meshBasicMaterial color={agentColor} toneMapped={false} transparent opacity={st === "pending" ? 0.45 : 1} />
      </mesh>
      {s.step.artifact && (
        <mesh position={[0, 0.34, 0]} rotation={[0.4, 0.6, 0]}>
          <tetrahedronGeometry args={[0.07, 0]} />
          <meshStandardMaterial color="#7cf3ff" emissive="#7cf3ff" emissiveIntensity={1} />
        </mesh>
      )}
      {labels && (hover || selected || live) && (
        <Html center position={[0, 0.55, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: s.color }}>
            <div className="max-w-[220px] truncate text-white">{s.step.idx}. {s.step.title}</div>
            <div><span style={{ color: agentColor }}>{s.step.agent_id}</span> · <span style={{ color: s.color }}>{st}</span>{s.step.attempts > 1 ? ` · ${s.step.attempts} attempts` : ""}</div>
          </div>
        </Html>
      )}
    </group>
  );
}

/** A spark that travels along the finished part of a running mission's path. */
function FlowPulse({ points }: { points: Vec3[] }) {
  const ref = useRef<THREE.Mesh>(null);
  const curve = useMemo(() => new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)), false, "centripetal", 0), [points]);
  useFrame((s) => { if (ref.current) ref.current.position.copy(curve.getPointAt((s.clock.elapsedTime * 0.35) % 1)); });
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.06, 12, 12]} />
      <meshBasicMaterial color="#ffffff" toneMapped={false} />
    </mesh>
  );
}

/** When you pick another mission, glide the view to it (camera keeps its angle). */
function FocusFollow({ pos, reduced }: { pos: Vec3; reduced: boolean }) {
  const get = useThree((s) => s.get);
  const camera = useThree((s) => s.camera);
  const key = pos.join(",");
  const first = useRef(true);
  useEffect(() => {
    const c = get().controls as unknown as { target: THREE.Vector3; update: () => void } | null;
    if (!c) return;
    // the first focus on arrival keeps the overview; later picks move the view
    if (first.current) { first.current = false; return; }
    const to = new THREE.Vector3(pos[0] * 0.75, pos[1] + 0.6, pos[2] * 0.75);
    const delta = to.clone().sub(c.target);
    const camTo = camera.position.clone().add(delta);
    if (reduced) { c.target.copy(to); camera.position.copy(camTo); c.update(); return; }
    const tl = gsap.timeline({ onUpdate: () => c.update() });
    tl.to(c.target, { x: to.x, y: to.y, z: to.z, duration: 0.8, ease: "power2.inOut" }, 0)
      .to(camera.position, { x: camTo.x, y: camTo.y, z: camTo.z, duration: 0.8, ease: "power2.inOut" }, 0);
    return () => { tl.kill(); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

