import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Stars } from "@react-three/drei";
import * as THREE from "three";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Caption, Label, pointer } from "./common";
import { policyData } from "./data";
import { layoutPolicies, PERMISSION_RING, type LockNode } from "./layout";

/**
 * Security: the Control Vault. A shield at the centre; every tool is a lock on the ring of its real
 * permission level. Pending approvals orbit as keys. On Emergency Stop the shield closes and turns orange.
 */
export function ControlVault({ q }: { q: QualityProfile }) {
  const a = useAura();
  const reduced = useExperience().reducedMotion;
  const policies = useSyncExternalStore(policyData.subscribe, policyData.get);
  const locks = useMemo(() => layoutPolicies(policies), [policies]);
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.5)} factor={2.4} fade speed={reduced ? 0 : 0.2} />
      <Shield halted={a.halted} reduced={reduced} />
      {Object.entries(PERMISSION_RING).map(([k, r]) => (
        <group key={k}>
          <mesh rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[r.r - 0.015, r.r + 0.015, 128]} />
            <meshBasicMaterial color={r.color} transparent opacity={0.45} side={THREE.DoubleSide} toneMapped={false} />
          </mesh>
          {q.labels && <Caption at={[0, 0.05, r.r + 0.25]} color={r.color}>{r.label}</Caption>}
        </group>
      ))}
      {locks.map((l) => <Lock key={l.policy.tool} l={l} labels={q.labels} />)}
      {a.approvals.slice(0, 8).map((ap, i) => <Key key={ap.id} i={i} reduced={reduced} label={ap.summary} labels={q.labels} />)}
    </>
  );
}

function Shield({ halted, reduced }: { halted: boolean; reduced: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => { if (ref.current && !reduced && !halted) ref.current.rotation.y += dt * 0.2; });
  const color = halted ? "#ff9b3b" : "#34d399";
  return (
    <group position={[0, 0.9, 0]}>
      <mesh ref={ref}>
        <icosahedronGeometry args={[0.75, 1]} />
        <meshBasicMaterial color={color} wireframe={!halted} transparent opacity={halted ? 0.85 : 0.6} toneMapped={false} />
      </mesh>
      <pointLight color={color} intensity={2} distance={8} />
      <Caption at={[0, -1.05, 0]} color={color}>{halted ? "Emergency stop: everything halted" : "All actions approval-first"}</Caption>
    </group>
  );
}

function Lock({ l, labels }: { l: LockNode; labels: boolean }) {
  const [hover, setHover] = useState(false);
  return (
    <group position={l.pos}
      onClick={(e) => { e.stopPropagation(); auraEvents.emit("ui.select"); }}
      onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
      onPointerOut={() => { setHover(false); pointer.out(); }}>
      <mesh position={[0, 0.08, 0]} scale={hover ? 1.4 : 1}>
        <boxGeometry args={[0.16, 0.16, 0.16]} />
        <meshStandardMaterial color={l.color} emissive={l.color} emissiveIntensity={0.8} />
      </mesh>
      <Label at={[0, 0.45, 0]} color={l.color} show={labels && hover}>
        <div className="text-white">{l.policy.label}</div>
        <div style={{ color: l.color }}>{l.policy.tool} · {l.policy.permission} · {l.policy.risk} risk</div>
      </Label>
    </group>
  );
}

function Key({ i, reduced, label, labels }: { i: number; reduced: boolean; label: string; labels: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const [hover, setHover] = useState(false);
  useFrame((s) => {
    if (!ref.current) return;
    const t = reduced ? 0 : s.clock.elapsedTime;
    const a = i * 0.8 + t * 0.4;
    ref.current.position.set(Math.cos(a) * 1.1, 1.9 + Math.sin(t * 2 + i) * 0.08, Math.sin(a) * 1.1);
  });
  return (
    <group ref={ref} onPointerOver={(e) => { e.stopPropagation(); setHover(true); }} onPointerOut={() => setHover(false)}>
      <mesh rotation={[0, 0, Math.PI / 4]}>
        <torusGeometry args={[0.07, 0.022, 6, 16]} />
        <meshBasicMaterial color="#e25cff" toneMapped={false} />
      </mesh>
      <Label at={[0, 0.25, 0]} color="#e25cff" show={labels && hover}><div className="max-w-[220px] truncate text-white">Waiting for you: {label}</div></Label>
    </group>
  );
}
