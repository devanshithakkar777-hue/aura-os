/** Global Intelligence globe: one glowing marker per country with market-relevant stories.
 * Marker size = number of stories, colour = average tone. Static when reduced effects are on. */
import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

export const CENTROIDS: Record<string, [number, number, string]> = {
  IN: [21, 78, "India"], US: [39, -98, "United States"], CN: [35, 104, "China"], TW: [23.7, 121, "Taiwan"], JP: [36, 138, "Japan"],
  KR: [36, 128, "South Korea"], GB: [54, -2, "United Kingdom"], DE: [51, 10, "Germany"], FR: [46, 2, "France"], RU: [61, 100, "Russia"],
  UA: [49, 32, "Ukraine"], SA: [24, 45, "Saudi Arabia"], IR: [32, 53, "Iran"], IL: [31, 35, "Israel"], AE: [24, 54, "UAE"],
  EU: [50.8, 4.4, "European Union"], PK: [30, 70, "Pakistan"], BD: [24, 90, "Bangladesh"], SG: [1.3, 103.8, "Singapore"], AU: [-25, 134, "Australia"],
};

export interface GlobePoint { code: string; count: number; tone: number }

function toVec(lat: number, lon: number, r: number) {
  const phi = (90 - lat) * (Math.PI / 180), th = (lon + 180) * (Math.PI / 180);
  return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
}

function Earth({ points, selected, onSelect, still }: { points: GlobePoint[]; selected: string | null; onSelect: (c: string | null) => void; still: boolean }) {
  const g = useRef<THREE.Group>(null);
  useFrame((_, dt) => { if (g.current && !still) g.current.rotation.y += dt * 0.06; });
  const max = Math.max(1, ...points.map((p) => p.count));
  const grid = useMemo(() => new THREE.SphereGeometry(1, 36, 24), []);
  return (
    <group ref={g} rotation={[0.35, -1.9, 0]}>
      <mesh geometry={grid}><meshBasicMaterial color="#17134a" transparent opacity={0.55} /></mesh>
      <mesh geometry={grid}><meshBasicMaterial color="#8f7dff" wireframe transparent opacity={0.13} /></mesh>
      {points.map((p) => {
        const c = CENTROIDS[p.code];
        if (!c) return null;
        const v = toVec(c[0], c[1], 1.02);
        const col = p.tone > 0.1 ? "#34d399" : p.tone < -0.1 ? "#f87171" : "#38cfff";
        const r = 0.025 + 0.06 * (p.count / max);
        return (
          <mesh key={p.code} position={v} onClick={(e) => { e.stopPropagation(); onSelect(selected === p.code ? null : p.code); }}>
            <sphereGeometry args={[selected === p.code ? r * 1.6 : r, 16, 16]} />
            <meshBasicMaterial color={col} transparent opacity={0.9} />
          </mesh>
        );
      })}
    </group>
  );
}

export function Globe({ points, selected, onSelect, still }: { points: GlobePoint[]; selected: string | null; onSelect: (c: string | null) => void; still: boolean }) {
  return (
    <div className="relative h-[340px] w-full" aria-label="Globe of countries in today's market news">
      <Canvas camera={{ position: [0, 0, 2.7], fov: 45 }} dpr={still ? 1 : [1, 1.5]} frameloop={still ? "demand" : "always"}>
        <Earth points={points} selected={selected} onSelect={onSelect} still={still} />
      </Canvas>
      <div className="absolute bottom-2 left-2 flex flex-wrap gap-1">
        {points.filter((p) => CENTROIDS[p.code]).sort((a, b) => b.count - a.count).map((p) => (
          <button key={p.code} onClick={() => onSelect(selected === p.code ? null : p.code)}
            className={`chip ${selected === p.code ? "border-aura-cyan/70 text-white" : ""}`}>{CENTROIDS[p.code][2]} · {p.count}</button>
        ))}
      </div>
    </div>
  );
}
