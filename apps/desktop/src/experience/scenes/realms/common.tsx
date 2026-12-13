import { Html } from "@react-three/drei";
import type { ReactNode } from "react";
import type { Vec3 } from "../operations/layout";

export const pointer = { over: () => { document.body.style.cursor = "pointer"; }, out: () => { document.body.style.cursor = ""; } };

export function Label({ at, children, color, show = true }: { at: Vec3; children: ReactNode; color?: string; show?: boolean }) {
  if (!show) return null;
  return (
    <Html center position={at} distanceFactor={11} zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
      <div className="orbit-label" style={{ borderColor: color }}>{children}</div>
    </Html>
  );
}

export function Caption({ at, children, color }: { at: Vec3; children: ReactNode; color?: string }) {
  return (
    <Html center position={at} distanceFactor={12} zIndexRange={[6, 0]} style={{ pointerEvents: "none" }}>
      <div className="lobe-label" style={color ? { color } : undefined}>{children}</div>
    </Html>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <Html center position={[0, 1.4, 0]} style={{ pointerEvents: "none" }}>
      <div className="orbit-label text-center">{children}</div>
    </Html>
  );
}
