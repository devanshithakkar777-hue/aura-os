import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Line, Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { auraEvents } from "../../events";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import type { Vec3 } from "../operations/layout";
import { layoutEntities, neighbours, sectorCentres, worldData, worldSelection, type EntityNode } from "./layout";

const YOU: Vec3 = [0, 0, 0];
const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

/**
 * World Model: the Knowledge Universe. You at the centre; the people, projects, goals and places in
 * your life as constellations by type. Confirmed items shine; items AURA only extracted from chats
 * are faint wireframes until you confirm them. Links are your real relations.
 */
export function KnowledgeEnvironment({ q }: { q: QualityProfile }) {
  const xp = useExperience();
  const reduced = xp.reducedMotion;
  const g = useSyncExternalStore(worldData.subscribe, worldData.get);
  const selected = useSyncExternalStore(worldSelection.subscribe, worldSelection.get);
  const nodes = useMemo(() => layoutEntities(g.entities), [g.entities]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const near = useMemo(() => neighbours(selected, g.relations), [selected, g.relations]);
  const sectors = useMemo(() => sectorCentres(nodes), [nodes]);
  const focus = (id: string) => selected === id || near.has(id);
  const pick = (id: string) => { auraEvents.emit("ui.select"); worldSelection.set(selected === id ? null : id); };

  return (
    <>
      <Stars radius={70} depth={50} count={Math.round(q.stars * 1.3)} factor={3.2} fade speed={reduced ? 0 : 0.3} />
      {q.sparkles > 0 && sectors.map((s) => (
        <Sparkles key={s.type} position={s.pos} count={Math.round(q.sparkles / 6)} scale={[2.2, 1.4, 2.2]} size={2.4}
          speed={reduced ? 0.03 : 0.15} color={s.color} opacity={0.35} />
      ))}
      <You color={xp.look.color} reduced={reduced} />
      {/* you know every confirmed thing directly: faint threads from the centre */}
      {nodes.filter((n) => n.confirmed).map((n) => (
        <Line key={`y-${n.id}`} points={[YOU, n.pos]} color="#3a3486" transparent opacity={selected ? 0.05 : 0.12} lineWidth={0.6} />
      ))}
      {g.relations.map((r) => {
        const a = byId.get(r.source_id), b = byId.get(r.target_id);
        if (!a || !b) return null;
        const lit = !!selected && (r.source_id === selected || r.target_id === selected);
        return (
          <group key={r.id}>
            <Line points={[a.pos, b.pos]} color={lit ? "#ffffff" : "#8f7dff"} transparent
              opacity={selected ? (lit ? 0.9 : 0.08) : r.confirmed ? 0.5 : 0.25} lineWidth={lit ? 1.8 : 1}
              dashed={!r.confirmed} dashSize={0.1} gapSize={0.08} />
            {lit && q.labels && (
              <Html center position={[(a.pos[0] + b.pos[0]) / 2, (a.pos[1] + b.pos[1]) / 2 + 0.12, (a.pos[2] + b.pos[2]) / 2]}
                distanceFactor={12} zIndexRange={[7, 0]} style={{ pointerEvents: "none" }}>
                <div className="lobe-label !text-[9px]">{r.kind.replace("_", " ")}</div>
              </Html>
            )}
          </group>
        );
      })}
      {nodes.map((n) => (
        <EntityStar key={n.id} n={n} selected={selected === n.id} dim={!!selected && !focus(n.id)} near={near.has(n.id)}
          reduced={reduced} labels={q.labels} onPick={pick} />
      ))}
      {q.labels && sectors.map((s) => (
        <Html key={`l-${s.type}`} center position={[s.pos[0] * 1.3, s.pos[1] + 1.05, s.pos[2] * 1.3]} distanceFactor={13}
          zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
          <div className="lobe-label" style={{ color: s.color }}>{s.type}s</div>
        </Html>
      ))}
      {!nodes.length && (
        <Html center position={[0, 1.2, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label text-center">Your world is empty so far.<br />Add someone or something, or update from your profile.</div>
        </Html>
      )}
    </>
  );
}

function You({ color, reduced }: { color: string; reduced: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((s) => { if (ref.current && !reduced) ref.current.scale.setScalar(1 + Math.sin(s.clock.elapsedTime * 0.8) * 0.06); });
  return (
    <group>
      <mesh ref={ref}>
        <sphereGeometry args={[0.32, 32, 32]} />
        <meshStandardMaterial color="#ffffff" emissive={color} emissiveIntensity={1.6} roughness={0.2} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.55, 0.57, 64]} />
        <meshBasicMaterial color={color} transparent opacity={0.5} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
      </mesh>
      <pointLight color={color} intensity={1.6} distance={9} />
      <Html center position={[0, -0.6, 0]} distanceFactor={12} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
        <div className="lobe-label">You</div>
      </Html>
    </group>
  );
}

function EntityStar({ n, selected, dim, near, reduced, labels, onPick }: {
  n: EntityNode; selected: boolean; dim: boolean; near: boolean; reduced: boolean; labels: boolean; onPick: (id: string) => void;
}) {
  const ref = useRef<THREE.Group>(null);
  const [hover, setHover] = useState(false);
  const seed = useMemo(() => [...n.id].reduce((s, c) => s + c.charCodeAt(0), 0) % 100, [n.id]);
  useFrame((s, dt) => {
    if (!ref.current) return;
    const t = s.clock.elapsedTime;
    if (!reduced) ref.current.rotation.y += dt * (n.confirmed ? 0.2 : 0.6);
    // unconfirmed items waver softly: present, but not yet trusted
    const waver = !n.confirmed && !reduced ? 0.9 + Math.sin(t * 1.3 + seed) * 0.1 : 1;
    ref.current.scale.setScalar((hover ? 1.45 : selected ? 1.35 : near ? 1.15 : 1) * waver);
  });
  const opacity = dim ? 0.18 : n.confirmed ? 1 : 0.5;
  return (
    <group position={n.pos}>
      <group ref={ref}
        onClick={(e) => { e.stopPropagation(); onPick(n.id); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); pointer.over(); }}
        onPointerOut={() => { setHover(false); pointer.out(); }}>
        {n.confirmed ? (
          <mesh>
            <sphereGeometry args={[n.size, 20, 20]} />
            <meshStandardMaterial color={n.color} emissive={n.color} emissiveIntensity={dim ? 0.2 : 1.3} transparent opacity={opacity} />
          </mesh>
        ) : (
          <mesh>
            <octahedronGeometry args={[n.size * 1.2, 0]} />
            <meshBasicMaterial color={n.color} wireframe transparent opacity={opacity} toneMapped={false} />
          </mesh>
        )}
        <mesh visible={false}><sphereGeometry args={[Math.max(0.26, n.size * 2), 8, 8]} /></mesh>
      </group>
      {selected && (
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <ringGeometry args={[n.size * 2.2, n.size * 2.35, 48]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.6} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
        </mesh>
      )}
      {labels && (hover || selected || near) && (
        <Html center position={[0, n.size + 0.3, 0]} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
          <div className="orbit-label" style={{ borderColor: n.color }}>
            <div className="max-w-[200px] truncate text-white">{n.entity.name}</div>
            <div style={{ color: n.color }}>{n.entity.type}{n.confirmed ? "" : " · not confirmed"}</div>
          </div>
        </Html>
      )}
    </group>
  );
}
