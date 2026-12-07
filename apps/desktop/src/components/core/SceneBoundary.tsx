import { Component, type ReactNode } from "react";
import { STATE_COLORS } from "../../lib/agentMeta";
import type { CoreState } from "../../lib/types";

export function webglAvailable(): boolean {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

/** If WebGL is missing or the 3D scene crashes, AURA keeps working with a lightweight 2D core. */
export class SceneBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(err: unknown) { console.error("3D scene failed, using 2D fallback", err); }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

export function FallbackCore({ state, onClick }: { state: CoreState; onClick: () => void }) {
  const color = STATE_COLORS[state];
  return (
    <div className="absolute inset-0 grid place-items-center bg-[radial-gradient(ellipse_at_center,#0b1530_0%,#03040b_70%)]">
      <button onClick={onClick} aria-label="Open conversation" className={`fallback-core fallback-core--${state}`}
        style={{ background: `radial-gradient(circle at 40% 35%, #ffffff, ${color} 40%, transparent 72%)`, boxShadow: `0 0 80px ${color}` }} />
      <div className="absolute bottom-40 text-xs text-slate-500">2D mode: 3D graphics are unavailable on this device</div>
    </div>
  );
}
