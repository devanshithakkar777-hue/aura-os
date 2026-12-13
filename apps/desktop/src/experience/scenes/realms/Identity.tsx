import { useMemo, useRef, useSyncExternalStore } from "react";
import { useFrame } from "@react-three/fiber";
import { Sparkles, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useExperience } from "../../ExperienceProvider";
import type { QualityProfile } from "../../quality";
import { Caption, Empty, Label } from "./common";
import { profileData } from "./data";
import { profileFacets } from "./layout";

const FACET_COLOR: Record<string, string> = { goals: "#fbbf24", projects: "#e25cff", skills: "#a78bfa", languages: "#38cfff", preferences: "#ff9bb5" };

/**
 * Profile: Identity. Your sigil at the centre; each part of the profile AURA uses (goals, projects,
 * skills, languages, preferences) is a ring carrying one bead per real entry. Empty rings stay faint.
 */
export function Identity({ q }: { q: QualityProfile }) {
  const reduced = useExperience().reducedMotion;
  const p = useSyncExternalStore(profileData.subscribe, profileData.get);
  const facets = useMemo(() => profileFacets(p), [p]);
  const group = useRef<THREE.Group>(null);
  useFrame((_, dt) => { if (group.current && !reduced) group.current.rotation.y += dt * 0.06; });
  if (!p) return <Empty>Loading your profile…</Empty>;
  return (
    <>
      <Stars radius={60} depth={40} count={Math.round(q.stars * 0.6)} factor={2.4} fade speed={reduced ? 0 : 0.2} />
      {q.sparkles > 0 && <Sparkles count={Math.round(q.sparkles * 0.4)} scale={[4, 3, 4]} position={[0, 0.8, 0]} size={2} speed={reduced ? 0.03 : 0.2} color="#ff9bb5" opacity={0.4} />}
      <mesh position={[0, 0.8, 0]}>
        <torusKnotGeometry args={[0.32, 0.07, 128, 12, 3, 5]} />
        <meshStandardMaterial color="#ff9bb5" emissive="#ff9bb5" emissiveIntensity={1} metalness={0.3} roughness={0.3} />
      </mesh>
      <pointLight position={[0, 0.8, 0]} color="#ff9bb5" intensity={1.6} distance={8} />
      {q.labels && <Caption at={[0, 0.15, 0]}>{p.display_name || "You"}</Caption>}
      <group ref={group}>
        {facets.map((f, fi) => {
          const r = 1.3 + fi * 0.55, color = FACET_COLOR[f.key];
          const tilt = 0.25 + fi * 0.12;
          return (
            <group key={f.key} position={[0, 0.8, 0]} rotation={[Math.PI / 2 - tilt, 0, fi * 0.9]}>
              <mesh>
                <torusGeometry args={[r, 0.008, 4, 128]} />
                <meshBasicMaterial color={color} transparent opacity={f.items.length ? 0.6 : 0.12} toneMapped={false} />
              </mesh>
              {f.items.slice(0, 16).map((item, i) => {
                const a = (i / Math.max(1, Math.min(16, f.items.length))) * Math.PI * 2;
                return (
                  <group key={item + i} position={[Math.cos(a) * r, Math.sin(a) * r, 0]}>
                    <mesh><sphereGeometry args={[0.07, 12, 12]} /><meshBasicMaterial color={color} toneMapped={false} /></mesh>
                    <Label at={[0, 0, 0.2]} color={color} show={q.labels && i === 0}><span className="text-slate-200">{f.label}: {item}{f.items.length > 1 ? ` +${f.items.length - 1}` : ""}</span></Label>
                  </group>
                );
              })}
            </group>
          );
        })}
      </group>
    </>
  );
}
