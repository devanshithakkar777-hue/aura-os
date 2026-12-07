import { AGENT_COLORS, AGENT_GLYPH, DASHBOARDS } from "../lib/agentMeta";
import { useAura } from "../lib/store";

export function AgentPanel() {
  const a = useAura();
  const dash = DASHBOARDS[a.dashboard];
  const active = new Set(a.route ? [a.route.primary, ...a.route.supporting] : []);
  const list = a.agents.filter((ag) => !dash.agents || dash.agents.includes(ag.id));
  const groups = list.reduce<Record<string, typeof list>>((acc, ag) => ((acc[ag.category] ??= []).push(ag), acc), {});
  return (
    <aside className="glass panel absolute left-18 top-20 bottom-36 z-10 w-60 overflow-y-auto p-3">
      <div className="panel-title">Agent ecosystem <span className="text-aura-soft/50">{list.length}</span></div>
      {Object.entries(groups).map(([cat, items]) => (
        <div key={cat} className="mb-3">
          <div className="mb-1 text-[10px] uppercase tracking-[0.18em] text-slate-500">{cat}</div>
          {items.map((ag) => (
            <button key={ag.id} onClick={() => a.setSelectedAgent(ag.id)}
              className={`agent-row ${active.has(ag.id) ? "agent-row--active" : ""} ${a.selectedAgent === ag.id ? "bg-white/5" : ""}`}>
              <span className="glyph" style={{ color: AGENT_COLORS[ag.id], borderColor: AGENT_COLORS[ag.id] }}>{AGENT_GLYPH[ag.id]}</span>
              <span className="truncate">{ag.name.replace(" Agent", "")}</span>
              {active.has(ag.id) && <span className="ml-auto text-[9px] uppercase text-aura-soft">{a.route?.primary === ag.id ? "lead" : "assist"}</span>}
            </button>
          ))}
        </div>
      ))}
    </aside>
  );
}
