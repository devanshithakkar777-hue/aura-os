import { useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { Html, Line } from "@react-three/drei";
import * as THREE from "three";
import { AGENT_COLORS, AGENT_GLYPH } from "../../lib/agentMeta";
import type { Agent, Route } from "../../lib/types";

interface Props {
  agents: Agent[];
  route: Route | null;
  visible: Set<string> | null; // agents in the current dashboard (null = all)
  selected: string | null;
  onSelect: (id: string) => void;
  reduced: boolean;
}

/** 15 agents orbiting the core. Routed agents light up and connect with animated energy beams. */
export function AgentConstellation({ agents, route, visible, selected, onSelect, reduced }: Props) {
  const group = useRef<THREE.Group>(null);
  const positions = useMemo(() => {
    const out: Record<string, THREE.Vector3> = {};
    agents.forEach((a, i) => {
      const t = (i / agents.length) * Math.PI * 2;
      const tilt = Math.sin(t * 3) * 0.55;
      out[a.id] = new THREE.Vector3(Math.cos(t) * 3.1, tilt, Math.sin(t) * 3.1);
    });
    return out;
  }, [agents]);

  useFrame((_, dt) => { if (group.current) group.current.rotation.y += dt * 0.04; });

  const active = new Set(route ? [route.primary, ...route.supporting] : []);
  return (
    <group ref={group}>
      {agents.map((a) => (
        <AgentNode key={a.id} agent={a} position={positions[a.id]} active={active.has(a.id)}
          primary={route?.primary === a.id} dimmed={visible !== null && !visible.has(a.id)}
          selected={selected === a.id} onSelect={onSelect} showLabel={!reduced} />
      ))}
      {route && [route.primary, ...route.supporting].map((id) => positions[id] && (
        <Beam key={`core-${id}`} from={new THREE.Vector3(0, 0, 0)} to={positions[id]} color={AGENT_COLORS[id]} />
      ))}
      {route && route.supporting.map((id) => positions[id] && positions[route.primary] && (
        <Beam key={`collab-${id}`} from={positions[route.primary]} to={positions[id]} color="#ffffff" thin />
      ))}
    </group>
  );
}

function AgentNode({ agent, position, active, primary, dimmed, selected, onSelect, showLabel }: {
  agent: Agent; position: THREE.Vector3; active: boolean; primary: boolean; dimmed: boolean; selected: boolean;
  onSelect: (id: string) => void; showLabel: boolean;
}) {
  const mesh = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);
  const color = AGENT_COLORS[agent.id] ?? "#ffffff";
  useFrame((state) => {
    if (!mesh.current) return;
    const base = primary ? 0.26 : active ? 0.2 : 0.13;
    const pulse = active ? Math.sin(state.clock.elapsedTime * 4) * 0.03 : 0;
    const s = (hover || selected ? base * 1.3 : base) + pulse;
    mesh.current.scale.lerp(new THREE.Vector3(s, s, s), 0.15);
  });
  return (
    <group position={position}>
      <mesh ref={mesh}
        onClick={(e) => { e.stopPropagation(); onSelect(agent.id); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
        onPointerOut={() => { setHover(false); document.body.style.cursor = ""; }}>
        <icosahedronGeometry args={[1, 2]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={active ? 2.2 : dimmed ? 0.15 : 0.7}
          transparent opacity={dimmed ? 0.25 : 0.95} roughness={0.3} metalness={0.4} />
      </mesh>
      {(showLabel || hover || active) && !dimmed && (
        <Html center distanceFactor={9} zIndexRange={[4, 0]} position={[0, 0.42, 0]} style={{ pointerEvents: "none" }}>
          <div className={`agent-label ${active ? "agent-label--active" : ""}`} style={{ borderColor: color, color }}>
            {hover || active || selected ? agent.name.replace(" Agent", "") : AGENT_GLYPH[agent.id]}
          </div>
        </Html>
      )}
    </group>
  );
}

function Beam({ from, to, color, thin = false }: { from: THREE.Vector3; to: THREE.Vector3; color: string; thin?: boolean }) {
  const ref = useRef<{ material: THREE.Material & { dashOffset: number } } | null>(null);
  const mid = from.clone().lerp(to, 0.5).add(new THREE.Vector3(0, thin ? 0.6 : 0.35, 0));
  const points = useMemo(() => new THREE.QuadraticBezierCurve3(from, mid, to).getPoints(40), [from, mid, to]);
  useFrame((_, dt) => { if (ref.current) ref.current.material.dashOffset -= dt * 1.8; });
  return (
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    <Line ref={ref as any} points={points} color={color} lineWidth={thin ? 1 : 2.2} dashed dashSize={0.25}
      gapSize={0.12} transparent opacity={thin ? 0.5 : 0.9} />
  );
}
