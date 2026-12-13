import { useEffect, useMemo, useState } from "react";
import { AgentStudio } from "../agents/AgentStudio";
import { UniverseLayout, ViewToggle, useUniverse } from "../components/UniverseLayout";
import { Card, Workspace } from "../components/Workspace";
import { agentStats } from "../experience/scenes/intelligence/layout";
import { AGENT_COLORS, AGENT_GLYPH } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Agent, Policy } from "../lib/types";

const PERM_STYLE: Record<string, string> = {
  automatic: "border-emerald-400/30 text-emerald-200", approval: "border-amber-400/30 text-amber-200",
  restricted: "border-red-400/30 text-red-200", connection: "border-sky-400/30 text-sky-200",
};

/** Agents: the 15 specialists plus your own (Agent Studio), with real scopes, work and activity. */
export function AgentsPage() {
  const a = useAura();
  const universe = useUniverse("agents");
  const [studio, setStudio] = useState<"new" | "edit" | null>(null);
  const [policies, setPolicies] = useState<Record<string, Policy>>({});
  useEffect(() => { api.policies().then((p) => setPolicies(Object.fromEntries(p.map((x) => [x.tool, x])))).catch(() => undefined); }, []);
  const custom = a.agents.filter((x) => x.id.startsWith("custom_")).length;
  const sel = a.agents.find((x) => x.id === a.selectedAgent) ?? a.agents[0];
  const recent = a.activity.filter((x) => x.agent_id === sel?.id).slice(0, 8);
  const missionSteps = a.missions.flatMap((m) => m.steps.filter((s) => s.agent_id === sel?.id).map((s) => ({ m, s }))).slice(0, 6);
  const stats = useMemo(() => (sel ? agentStats(sel.id, a.missions) : null), [sel, a.missions]);
  const subtitle = `15 specialists${custom ? ` and ${custom} of your own` : ""}, coordinated by the orchestrator.`;
  const actions = <>
    <button className="btn" onClick={() => setStudio("new")}>+ New agent</button>
    <ViewToggle screen="agents" />
  </>;

  const detail = studio ? <div><AgentStudio editing={studio === "edit" ? sel ?? null : null} onDone={() => setStudio(null)} /></div> : sel && (
    <div className="space-y-4">
      <Card title={sel.name}>
        <p className="text-xs text-slate-300">{sel.description}</p>
        <div className="mt-1 text-[10px] text-slate-500">{sel.category}</div>
        <div className="mt-3 text-[10px] uppercase tracking-wider text-slate-500">Capabilities</div>
        <ul className="mt-1 list-disc pl-4 text-xs text-slate-300">{sel.capabilities.map((c) => <li key={c}>{c}</li>)}</ul>
        <div className="mt-3 text-[10px] uppercase tracking-wider text-slate-500">Tool scope and permission</div>
        <div className="mt-1 flex flex-wrap gap-1">{sel.allowed_tools.map((t) => {
          const p = policies[t];
          return <span key={t} className={`tool-badge ${p ? PERM_STYLE[p.permission] ?? "border-aura-line/20 text-aura-ink" : "border-aura-line/20 text-aura-ink"}`}
            title={p ? `${p.label}: ${p.permission}, ${p.risk} risk` : t}>{t}{p ? ` · ${p.permission}` : ""}</span>;
        })}</div>
        <div className="mt-4 flex gap-2">
          <button className="btn" onClick={() => { a.setChatOpen(true); a.setScreen("command"); }}>Talk to AURA</button>
          {sel.id.startsWith("custom_") && <button className="btn" onClick={() => setStudio("edit")}>Edit</button>}
        </div>
      </Card>
      {stats && (
        <Card title="Now and track record">
          {stats.current ? (
            <button className="block w-full text-left text-xs text-amber-200 hover:underline"
              onClick={() => { a.setFocusMission(stats.current!.missionId); a.setScreen("missions"); }}>
              {stats.current.status === "waiting" ? "Waiting for approval" : "Working"}: {stats.current.step} <span className="text-slate-500">· {stats.current.missionTitle}</span>
            </button>
          ) : <div className="text-xs text-slate-500">Not on any mission step right now.</div>}
          <div className="mt-2 grid grid-cols-3 gap-2 text-center">
            <Stat label="steps done" value={stats.stepsDone} />
            <Stat label="failed" value={stats.stepsFailed} />
            <Stat label="retries" value={stats.retries} />
          </div>
          <div className="mt-2 text-[11px] text-slate-400">
            {stats.successRate === null ? "No finished mission steps yet, so no success rate." : `Success rate ${Math.round(stats.successRate * 100)}% over ${stats.stepsDone + stats.stepsFailed} finished steps.`}
            {" "}Recorded actions: {sel.activity_count}.
          </div>
        </Card>
      )}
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
  );

  if (universe.on) {
    const cats = [...new Set(a.agents.map((x) => x.category || "Other"))].sort();
    return (
      <UniverseLayout title="Agents" subtitle="The Intelligence Lab. Size shows activity, links show real handoffs between agents."
        actions={actions} rightLabel="Agent details" right={detail} left={
          <div className="space-y-3">
            {cats.map((c) => (
              <div key={c}>
                <div className="mb-1 text-[10px] uppercase tracking-wider text-slate-500">{c}</div>
                {a.agents.filter((x) => (x.category || "Other") === c).map((ag) => <AgentRow key={ag.id} ag={ag} on={sel?.id === ag.id} onPick={a.setSelectedAgent} />)}
              </div>
            ))}
          </div>
        } />
    );
  }
  return (
    <Workspace title="Agents" subtitle={subtitle} actions={actions}>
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
        {detail}
      </div>
    </Workspace>
  );
}

function AgentRow({ ag, on, onPick }: { ag: Agent; on: boolean; onPick: (id: string) => void }) {
  return (
    <button onClick={() => onPick(ag.id)} data-sound="ui.select" data-testid={`agent-row-${ag.id}`}
      className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12.5px] transition ${on ? "bg-aura-violet/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
      <span className="glyph !h-5 !w-5 !text-[10px]" style={{ color: AGENT_COLORS[ag.id], borderColor: AGENT_COLORS[ag.id] }}>{AGENT_GLYPH[ag.id]}</span>
      <span className="truncate">{ag.name.replace(" Agent", "")}</span>
      <span className="ml-auto text-[10px] text-slate-500">{ag.activity_count}</span>
    </button>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-white/5 bg-white/[0.02] py-1.5">
      <div className="text-sm text-white">{value}</div>
      <div className="text-[10px] text-slate-500">{label}</div>
    </div>
  );
}
