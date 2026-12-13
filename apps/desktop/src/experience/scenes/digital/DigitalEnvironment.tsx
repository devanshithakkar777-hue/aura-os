import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Line, Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useAura } from "../../../lib/store";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import type { Vec3 } from "../operations/layout";
import { layoutWorkspaces, workspaceSelection, type WorkspaceNode } from "./layout";

const HUB: Vec3 = [0, 0, 1.6];
const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };
const PILLAR_COLOR = { missions: "#ffc857", tasks: "#38cfff", conversations: "#c6bfff" } as const;

/**
 * Workspaces: the Digital Environment. Each workspace is a platform in its own colour around the
 * "Everything" hub. Pillars are its real counts of missions, tasks and chats; a folder block shows a
 * linked folder; the active workspace is raised and connected to the hub by a beam.
 */
export function DigitalEnvironment({ q }: { q: QualityProfile }) {
  const aura = useAura();
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const selected = useSyncExternalStore(workspaceSelection.subscribe, workspaceSelection.get);
  const nodes = useMemo(() => layoutWorkspaces(aura.workspaces), [aura.workspaces]);
  const fit = useMemo(() => {
    const maxX = nodes.reduce((m, n) => Math.max(m, Math.abs(n.pos[0])), 0);
    return maxX > 0 ? Math.min(1.25, 3.2 / maxX) : 1;
  }, [nodes]);
  const anyActive = nodes.some((n) => n.active);
  const pick = (id: string | null) => { auraEvents.emit("ui.select"); workspaceSelection.set(id); };

  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.6)} factor={2.6} fade speed={reduced ? 0 : 0.3} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.5)} scale={[14, 5, 10]} size={1.4} speed={reduced ? 0.03 : 0.2} color="#56f0c3" opacity={0.3} />}
      <gridHelper args={[30, 30, "#1f6f62", "#123a40"]} position={[0, -0.6, 0]} />
      <group scale={fit}>
        <Hub active={!anyActive} selected={selected === null} reduced={reduced} labels={q.labels} onPick={() => pick(null)} />
        {nodes.map((n) => (
          <Platform key={n.id} n={n} selected={selected === n.id} reduced={reduced} labels={q.labels} onPick={() => pick(n.id)} />
        ))}
        {nodes.filter((n) => n.active).map((n) => (
          <Line key={`b-${n.id}`} points={[[HUB[0], 0.05, HUB[2]], [n.pos[0], n.pos[1] + 0.05, n.pos[2]]]} color={n.color} lineWidth={2} transparent opacity={0.85} />
        ))}
      </group>
      {!nodes.length && (
        <Html center position={[0, 1.4, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label text-center">No workspaces yet.<br />Create one on the right to keep a venture or course apart.</div>
        </Html>
      )}
    </>
  );
}

function Hub({ active, selected, reduced, labels, onPick }: { active: boolean; selected: boolean; reduced: boolean; labels: boolean; onPick: () => void }) {
  const ring = useRef<THREE.Mesh>(null);
  useFrame((_, dt) => { if (ring.current && !reduced) ring.current.rotation.z += dt * (active ? 0.6 : 0.15); });
  return (
    <group position={HUB} onClick={(e) => { e.stopPropagation(); onPick(); }}
      onPointerOver={(e) => { e.stopPropagation(); pointer.over(); }} onPointerOut={pointer.out}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[0.7, 48]} />
        <meshBasicMaterial color="#0e2a33" transparent opacity={0.8} />
      </mesh>
      <mesh ref={ring} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <ringGeometry args={[0.66, 0.72, 48, 1, 0, Math.PI * 1.6]} />
        <meshBasicMaterial color="#56f0c3" transparent opacity={active ? 0.95 : 0.4} side={THREE.DoubleSide} toneMapped={false} />
      </mesh>
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
          <ringGeometry args={[0.82, 0.85, 48]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.6} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      )}
      {labels && (
        <Html center position={[0, 0.35, 0]} distanceFactor={11} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
          <div className="lobe-label">Everything{active ? " · active" : ""}</div>
        </Html>
      )}
    </group>
  );
}

function Platform({ n, selected, reduced, labels, onPick }: { n: WorkspaceNode; selected: boolean; reduced: boolean; labels: boolean; onPick: () => void }) {
  const ref = useRef<THREE.Group>(null);
  const folder = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const w = n.workspace;
  useFrame((s, dt) => {
    const t = s.clock.elapsedTime;
    if (ref.current) ref.current.position.y = n.pos[1] + (n.active && !reduced ? Math.sin(t * 1.1) * 0.05 : 0);
    if (folder.current && !reduced) folder.current.rotation.y += dt * 0.5;
  });
  return (
    <group ref={ref} position={n.pos}
      onClick={(e) => { e.stopPropagation(); onPick(); }}
      onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
      onPointerOut={() => { setHover(false); pointer.out(); }}>
      <mesh>
        <cylinderGeometry args={[0.85, 0.9, 0.08, 6]} />
        <meshStandardMaterial color="#0c1530" emissive={n.color} emissiveIntensity={n.active ? 0.35 : 0.08} metalness={0.4} roughness={0.4} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.045, 0]}>
        <ringGeometry args={[0.8, 0.86, 6]} />
        <meshBasicMaterial color={n.color} transparent opacity={n.active || hover || selected ? 1 : 0.5} side={THREE.DoubleSide} toneMapped={false} />
      </mesh>
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
          <ringGeometry args={[0.98, 1.01, 6]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.7} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      )}
      {n.pillars.map((p, i) => (
        <mesh key={p.key} position={[-0.32 + i * 0.32, 0.04 + p.height / 2, -0.1]}>
          <boxGeometry args={[0.16, p.height, 0.16]} />
          <meshStandardMaterial color={PILLAR_COLOR[p.key]} emissive={PILLAR_COLOR[p.key]} emissiveIntensity={p.count ? 0.9 : 0.1} transparent opacity={p.count ? 0.95 : 0.35} />
        </mesh>
      ))}
      {w.folder && (
        <mesh ref={folder} position={[0.45, 0.32, 0.35]}>
          <boxGeometry args={[0.2, 0.15, 0.04]} />
          <meshBasicMaterial color={n.color} wireframe toneMapped={false} />
        </mesh>
      )}
      {n.active && !reduced && (
        <mesh position={[0, 1.2, 0]}>
          <cylinderGeometry args={[0.05, 0.4, 2.4, 16, 1, true]} />
          <meshBasicMaterial color={n.color} transparent opacity={0.12} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
        </mesh>
      )}
      {labels && (
        <Html center position={[0, 1.15, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: n.color }}>
            <div className="text-white">{w.name}{n.active ? " · active" : ""}</div>
            {(hover || selected) && <div className="text-slate-300">{n.pillars.map((p) => `${p.count} ${p.label}`).join(" · ")}{w.folder ? " · folder" : ""}</div>}
          </div>
        </Html>
      )}
    </group>
  );
}
