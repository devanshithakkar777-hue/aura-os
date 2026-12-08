import { useState } from "react";
import { AgentStudio } from "../agents/AgentStudio";
import { Card, Workspace } from "../components/Workspace";
import { AGENT_COLORS, AGENT_GLYPH } from "../lib/agentMeta";
import { useAura } from "../lib/store";

/** Agents: the 15 specialists plus your own (Agent Studio), with real scopes and recent activity. */
export function AgentsPage() {
  const a = useAura();
  const [studio, setStudio] = useState<"new" | "edit" | null>(null);
  const custom = a.agents.filter((x) => x.id.startsWith("custom_")).length;
  const sel = a.agents.find((x) => x.id === a.selectedAgent) ?? a.agents[0];
  const recent = a.activity.filter((x) => x.agent_id === sel?.id).slice(0, 8);
  const missionSteps = a.missions.flatMap((m) => m.steps.filter((s) => s.agent_id === sel?.id).map((s) => ({ m, s }))).slice(0, 6);
  return (
    <Workspace title="Agents" subtitle={`15 specialists${custom ? ` and ${custom} of your own` : ""}, coordinated by the orchestrator.`}
      actions={<button className="btn" onClick={() => setStudio("new")}>+ New agent</button>}>
      <div className="grid grid-cols-[1fr_360px] gap-5">
        <div className="grid grid-cols-3 gap-3 xl:grid-cols-4">
          {a.agents.map((ag) => (
            <button key={ag.id} onClick={() => a.setSelectedAgent(ag.id)}
              className={`rounded-2xl border p-3 text-left transition ${sel?.id === ag.id ? "border-aura-line/40 bg-aura-violet/10" : "border-white/5 bg-white/[0.02] hover:bg-white/5"}`}>
              <div className="flex items-center gap-2">
                <span className="glyph" style={{ color: AGENT_COLORS[ag.id], borderColor: AGENT_COLORS[ag.id] }}>{AGENT_GLYPH[ag.id]}</span>
                <span className="text-[13px] text-slate-100">{ag.name.replace(" Agent", "")}</span>
              </div>
              <div className="mt-2 line-clamp-2 text-[11px] text-slate-400">{ag.description}</div>
              <div className="mt-2 text-[10px] text-slate-500">{ag.category}</div>
            </button>
          ))}
        </div>
        {studio ? <div><AgentStudio editing={studio === "edit" ? sel ?? null : null} onDone={() => setStudio(null)} /></div> : sel && (
          <div className="space-y-4">
            <Card title={sel.name}>
              <p className="text-xs text-slate-300">{sel.description}</p>
              <div className="mt-3 text-[10px] uppercase tracking-wider text-slate-500">Capabilities</div>
              <ul className="mt-1 list-disc pl-4 text-xs text-slate-300">{sel.capabilities.map((c) => <li key={c}>{c}</li>)}</ul>
              <div className="mt-3 text-[10px] uppercase tracking-wider text-slate-500">Tool scope</div>
              <div className="mt-1 flex flex-wrap gap-1">{sel.allowed_tools.map((t) => <span key={t} className="tool-badge border-aura-line/20 text-aura-ink">{t}</span>)}</div>
              <div className="mt-4 flex gap-2">
                <button className="btn" onClick={() => { a.setChatOpen(true); a.setScreen("command"); }}>Talk to AURA</button>
                {sel.id.startsWith("custom_") && <button className="btn" onClick={() => setStudio("edit")}>Edit</button>}
              </div>
            </Card>
            <Card title="Mission work">
              {missionSteps.length ? missionSteps.map(({ m, s }) => (
                <button key={s.id} className="block w-full truncate text-left text-xs text-slate-300 hover:text-aura-ink"
                  onClick={() => { a.setFocusMission(m.id); a.setScreen("missions"); }}>{s.status === "done" ? "✓" : "○"} {s.title} <span className="text-slate-500">· {m.title}</span></button>
              )) : <div className="text-xs text-slate-500">No mission steps assigned yet.</div>}
            </Card>
            <Card title="Recent activity">
              {recent.length ? recent.map((x) => <div key={x.id} className="truncate text-xs text-slate-400">{x.summary}</div>)
                : <div className="text-xs text-slate-500">Nothing yet.</div>}
            </Card>
          </div>
        )}
      </div>
    </Workspace>
  );
}
