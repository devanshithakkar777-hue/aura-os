import { useMemo } from "react";
import type { Overview, WorldNode } from "../lib/types";

const COLORS: Record<WorldNode["type"], string> = {
  you: "#ffffff", project: "#e25cff", goal: "#ffcf5e", tasks: "#4cc9ff", missions: "#a78bfa", memories: "#8ff3ff",
  conversations: "#7c9cff", agents: "#9dff6b", integration: "#6b6a9a",
};

/** Your World: a radial graph of real records (profile projects and goals) and live counts.
 *  Integrations that are not connected are drawn dim with a dashed link. */
export function WorldGraph({ data, onOpen }: { data: Overview | null; onOpen: (screen: string) => void }) {
  const layout = useMemo(() => {
    if (!data) return null;
    const pos: Record<string, { x: number; y: number }> = { you: { x: 150, y: 92 } };
    const ring = data.nodes.filter((n) => n.type !== "you");
    ring.forEach((n, i) => {
      const t = (i / ring.length) * Math.PI * 2 - Math.PI / 2;
      const rx = n.type === "integration" ? 128 : n.type === "project" || n.type === "goal" ? 70 : 108;
      const ry = n.type === "integration" ? 80 : n.type === "project" || n.type === "goal" ? 44 : 68;
      pos[n.id] = { x: 150 + Math.cos(t) * rx, y: 92 + Math.sin(t) * ry };
    });
    return pos;
  }, [data]);
  if (!data || !layout) return <div className="h-[184px] text-xs text-slate-500">Loading…</div>;
  const target: Partial<Record<WorldNode["type"], string>> = {
    tasks: "tasks", missions: "missions", memories: "memory", agents: "agents", conversations: "command",
    integration: "integrations", project: "profile", goal: "profile", you: "profile",
  };
  return (
    <svg viewBox="0 0 300 184" className="h-[184px] w-full">
      {data.edges.map((e) => layout[e.source] && layout[e.target] && (
        <line key={`${e.source}-${e.target}`} x1={layout[e.source].x} y1={layout[e.source].y} x2={layout[e.target].x}
          y2={layout[e.target].y} stroke="#a78bfa" strokeOpacity={e.source === "you" ? 0.25 : 0.5} strokeWidth={0.8} />
      ))}
      {data.nodes.filter((n) => n.type === "integration").map((n) => (
        <line key={`dim-${n.id}`} x1={150} y1={92} x2={layout[n.id].x} y2={layout[n.id].y} stroke="#64748b"
          strokeOpacity={0.3} strokeDasharray="2 3" strokeWidth={0.8} />
      ))}
      {data.nodes.map((n) => {
        const p = layout[n.id];
        const r = n.type === "you" ? 9 : n.type === "integration" ? 4 : 5 + Math.min(5, Math.log2((n.count ?? 0) + 1));
        const label = n.count != null && n.type !== "project" ? `${n.label} ${n.count}` : n.label;
        return (
          <g key={n.id} className="cursor-pointer" opacity={n.connected ? 1 : 0.4} onClick={() => onOpen(target[n.type] ?? "command")}>
            <title>{n.connected ? label : `${n.label}: not connected`}</title>
            <circle cx={p.x} cy={p.y} r={r} fill={COLORS[n.type]} fillOpacity={n.type === "you" ? 0.95 : 0.75}
              style={{ filter: n.connected ? `drop-shadow(0 0 4px ${COLORS[n.type]})` : undefined }} />
            <text x={p.x} y={p.y + r + 8} textAnchor="middle" fontSize={7.5} fill="#cbd5e1">
              {label.length > 18 ? label.slice(0, 17) + "…" : label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
