import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Line, Stars } from "@react-three/drei";
import * as THREE from "three";
import { AGENT_COLORS } from "../../../lib/agentMeta";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import type { Vec3 } from "../operations/layout";
import { firstBlock, layoutSimulation, simData, simSelection, type SimNode } from "./layout";

const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

/**
 * Simulation Lab: the Simulation Chamber. A holographic floor where the dry-run plan appears as a
 * ghost path: every step in wireframe, coloured by what would happen (model call, automatic, your
 * approval, blocked). Risk shows as a halo. A scan ring sweeps while AURA plans. Nothing here is real
 * execution, so everything stays translucent.
 */
export function SimulationEnvironment({ q }: { q: QualityProfile }) {
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const { sim, busy } = useSyncExternalStore(simData.subscribe, simData.get);
  const selected = useSyncExternalStore(simSelection.subscribe, simSelection.get);
  const nodes = useMemo(() => layoutSimulation(sim?.steps ?? []), [sim]);
  const block = firstBlock(nodes);
  const path = useMemo<Vec3[]>(() => nodes.map((n) => n.pos), [nodes]);
  const pick = (idx: number) => { auraEvents.emit("ui.select"); simSelection.set(selected === idx ? null : idx); };

  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.5)} factor={2.4} fade speed={reduced ? 0 : 0.2} />
      <gridHelper args={[16, 32, "#2fd3ff", "#0f3346"]} position={[0, 0, 0]} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]}>
        <circleGeometry args={[6, 64]} />
        <meshBasicMaterial color="#031421" transparent opacity={0.7} />
      </mesh>
      <ScanRing active={busy} reduced={reduced} />
      {path.length > 1 && (
        <Line points={block === null ? path : path.slice(0, block + 1)} color="#5ee7ff" lineWidth={1.6} transparent opacity={0.7} dashed dashSize={0.15} gapSize={0.08} />
      )}
      {block !== null && block < path.length - 1 && (
        <Line points={path.slice(block)} color="#ff6b6b" lineWidth={1} transparent opacity={0.3} dashed dashSize={0.06} gapSize={0.12} />
      )}
      {!reduced && path.length > 1 && <Probe points={block === null ? path : path.slice(0, block + 1)} />}
      {nodes.map((n, i) => (
        <GhostStep key={n.step.idx} n={n} selected={selected === n.step.idx} after={block !== null && i > block}
          reduced={reduced} labels={q.labels} onPick={() => pick(n.step.idx)} />
      ))}
      {!sim && !busy && (
        <Html center position={[0, 1.2, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label text-center">Describe a mission and press Simulate.<br />The dry run appears here; nothing runs.</div>
        </Html>
      )}
      {busy && (
        <Html center position={[0, 1.2, 0]} style={{ pointerEvents: "none" }}>
          <div className="lobe-label" style={{ color: "#5ee7ff" }}>Planning the dry run…</div>
        </Html>
      )}
    </>
  );
}

function ScanRing({ active, reduced }: { active: boolean; reduced: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((s) => {
    if (!ref.current) return;
    const t = s.clock.elapsedTime;
    const k = reduced ? 0.5 : (t * (active ? 0.9 : 0.18)) % 1;
    ref.current.scale.setScalar(0.3 + k * 5.5);
    (ref.current.material as THREE.MeshBasicMaterial).opacity = (active ? 0.7 : 0.25) * (1 - k);
  });
  return (
    <mesh ref={ref} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
      <ringGeometry args={[0.97, 1, 96]} />
      <meshBasicMaterial color="#5ee7ff" transparent opacity={0.4} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
    </mesh>
  );
}

/** A probe that walks the plan until it would stop. */
function Probe({ points }: { points: Vec3[] }) {
  const ref = useRef<THREE.Mesh>(null);
  const curve = useMemo(() => new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)), false, "centripetal", 0), [points]);
  useFrame((s) => { if (ref.current) ref.current.position.copy(curve.getPointAt((s.clock.elapsedTime * 0.18) % 1)); });
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.06, 12, 12]} />
      <meshBasicMaterial color="#ffffff" toneMapped={false} />
    </mesh>
  );
}

function GhostStep({ n, selected, after, reduced, labels, onPick }: {
  n: SimNode; selected: boolean; after: boolean; reduced: boolean; labels: boolean; onPick: () => void;
}) {
  const ref = useRef<THREE.Group>(null);
  const halo = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const s = n.step;
  useFrame((st, dt) => {
    const t = st.clock.elapsedTime;
    if (ref.current) {
      if (!reduced) ref.current.rotation.y += dt * 0.6;
      ref.current.scale.setScalar(hover ? 1.3 : selected ? 1.2 : 1);
    }
    if (halo.current && n.risk > 0) {
      const p = reduced ? 1 : 1 + Math.sin(t * (1 + n.risk)) * 0.08;
      halo.current.scale.setScalar(p);
    }
  });
  const opacity = after ? 0.25 : 0.9;
  return (
    <group position={n.pos}>
      <mesh position={[0, -0.33, 0]}>
        <cylinderGeometry args={[0.005, 0.005, 0.66, 4]} />
        <meshBasicMaterial color={n.color} transparent opacity={0.4} />
      </mesh>
      <group ref={ref}
        onClick={(e) => { e.stopPropagation(); onPick(); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        {n.gate ? (
          <mesh rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.18, 0.03, 8, 32]} />
            <meshBasicMaterial color={n.color} wireframe transparent opacity={opacity} toneMapped={false} /></mesh>
        ) : n.blocked ? (
          <mesh><boxGeometry args={[0.32, 0.32, 0.06]} />
            <meshBasicMaterial color={n.color} wireframe transparent opacity={opacity} toneMapped={false} /></mesh>
        ) : (
          <mesh><icosahedronGeometry args={[0.16, 0]} />
            <meshBasicMaterial color={n.color} wireframe transparent opacity={opacity} toneMapped={false} /></mesh>
        )}
        <mesh visible={false}><sphereGeometry args={[0.32, 8, 8]} /></mesh>
      </group>
      <mesh position={[0.26, 0.1, 0]}>
        <sphereGeometry args={[0.04, 10, 10]} />
        <meshBasicMaterial color={AGENT_COLORS[s.agent_id] ?? "#a5b4fc"} transparent opacity={opacity} toneMapped={false} />
      </mesh>
      {n.risk > 0 && (
        <mesh ref={halo} rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.32, 0]}>
          <ringGeometry args={[0.28, 0.3 + n.risk * 0.05, 32]} />
          <meshBasicMaterial color={n.risk >= 3 ? "#ff6b6b" : n.risk === 2 ? "#fbbf24" : "#34d399"} transparent opacity={0.55} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      )}
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.31, 0]}>
          <ringGeometry args={[0.42, 0.45, 40]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.7} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      )}
      {labels && (hover || selected || n.gate || n.blocked) && (
        <Html center position={[0, 0.48, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: n.color }}>
            <div className="max-w-[200px] truncate text-white">{s.idx}. {s.title}</div>
            <div style={{ color: n.color }}>{s.agent} · {n.gate ? "needs your approval" : n.blocked ? (s.decision === "denied" ? "would be blocked" : "needs a connection") : s.decision === "auto" ? "automatic" : "model call"}</div>
          </div>
        </Html>
      )}
    </group>
  );
}
