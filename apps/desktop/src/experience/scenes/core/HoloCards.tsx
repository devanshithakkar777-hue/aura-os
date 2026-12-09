import { useEffect, useState } from "react";
import { Html } from "@react-three/drei";
import { ACTIONS } from "../../../command/actions";
import type { MissionKind } from "../../../lib/types";

// Two curved tiers around the orb (x, y, z, rotationY). Left: research, build, create, automate;
// right: analyze, plan, execute, learn. The centre stays clear so the core is always visible.
const SLOTS: [number, number, number, number][] = [
  [-4.4, 1.35, -0.1, 0.75], [-2.6, 1.2, 0.9, 0.42], [-4.0, -0.4, 0.7, 0.62], [-2.3, -0.55, 1.6, 0.32],
  [2.3, -0.55, 1.6, -0.32], [4.0, -0.4, 0.7, -0.62], [2.6, 1.2, 0.9, -0.42], [4.4, 1.35, -0.1, -0.75],
];

/** Curved holographic action cards around the orb. Each opens the mission composer for its kind. */
export function HoloCards({ onPick, busy, counts }: {
  onPick: (kind: MissionKind) => void; busy: Set<string>; counts: Record<string, number>;
}) {
  // Mount after the first frame: drei's Html can lose its first portal if it mounts in the same
  // tick as the canvas (seen with React 19), which dropped one card.
  const [ready, setReady] = useState(false);
  useEffect(() => { const id = requestAnimationFrame(() => setReady(true)); return () => cancelAnimationFrame(id); }, []);
  if (!ready) return null;
  return (
    <group position={[0, -0.1, 0]}>
      {ACTIONS.map((a, i) => {
        const [x, y, z, ry] = SLOTS[i];
        return (
          <Html key={a.kind} transform position={[x, y, z]} rotation={[0, ry, 0]}
            distanceFactor={4.2} zIndexRange={[6, 0]}>
            <button data-sound="ui.select" data-sound-hover className={`holo-card ${busy.has(a.kind) ? "holo-card--busy" : ""}`} onClick={() => onPick(a.kind)}
              aria-label={`Start a ${a.label} mission`}>
              <div className="icon text-aura-soft">{a.icon}</div>
              <div className="mt-3 text-[15px] font-semibold tracking-wide">{a.label}</div>
              <div className="mt-1 text-[10.5px] leading-snug text-aura-ink/60">{a.hint}</div>
              <div className="mt-2 text-[10px] text-aura-soft/70">
                {busy.has(a.kind) ? "● running" : counts[a.kind] ? `${counts[a.kind]} done` : "Start mission"}
              </div>
            </button>
          </Html>
        );
      })}
    </group>
  );
}
