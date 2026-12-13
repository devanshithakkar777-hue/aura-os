import { useEffect, useMemo, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { evolutionData, usePublish } from "../experience/scenes/realms/data";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Evolution, EvolutionWeek, Suggestion } from "../lib/types";

function Bars({ weeks, field, color, label }: { weeks: EvolutionWeek[]; field: keyof EvolutionWeek; color: string; label: string }) {
  const vals = weeks.map((w) => Number(w[field] ?? 0));
  const max = Math.max(1, ...vals);
  return (
    <div>
      <div className="mb-1 flex justify-between text-[11px] text-slate-400"><span>{label}</span><span className="text-slate-200">{vals[vals.length - 1]} this week</span></div>
      <div className="flex h-16 items-end gap-1">
        {weeks.map((w, i) => (
          <div key={w.week} className="flex-1 rounded-t" title={`Week of ${w.week}: ${vals[i]}`}
            style={{ height: `${Math.max(4, (vals[i] / max) * 100)}%`, background: vals[i] ? color : "rgba(255,255,255,0.06)" }} />
        ))}
      </div>
    </div>
  );
}

/** Dream Engine suggestions and Personal Evolution: trends from your own records, nothing estimated. */
export function EvolutionPage() {
  const a = useAura();
  const [ev, setEv] = useState<Evolution | null>(null);
  const [history, setHistory] = useState<Suggestion[]>([]);
  const published = useMemo(() => ({ ev, history }), [ev, history]);
  usePublish(evolutionData, published);
  const [msg, setMsg] = useState("");
  const load = () => {
    api.evolution(8).then(setEv).catch(() => undefined);
    api.suggestions("").then((s) => setHistory(s.filter((x) => x.status !== "pending"))).catch(() => undefined);
  };
  useEffect(load, []);
  const weeks = ev?.weeks ?? [];
  const rate = weeks.filter((w) => w.success_rate !== null);

  return (
    <Workspace screen="evolution" title="Dream Engine & Evolution" subtitle="A daily review of your data that suggests next steps (never acts), and how your weeks are trending."
      actions={<button className="btn" onClick={async () => { const r = await api.runDream(); setMsg(`${r.added} new suggestions`); void a.refresh(); load(); }}>Review now</button>}>
      <div className="grid grid-cols-[1fr_380px] gap-5">
        <div className="space-y-4">
          <Card title="Suggestions">
            {msg && <div className="mb-2 text-xs text-aura-soft">{msg}</div>}
            <div className="space-y-2">
              {a.suggestions.map((s) => (
                <div key={s.id} className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
                  <div className="text-sm text-slate-100">{s.title}</div>
                  <div className="mt-0.5 text-xs text-slate-400">{s.detail}</div>
                  <div className="mt-1 text-[11px] text-slate-500">Why: {s.reason}</div>
                  <div className="mt-2 flex gap-2">
                    <button className="btn btn--approve" onClick={() => void a.decideSuggestion(s.id, true)}>{s.action.type === "open" ? "Open" : s.action.type === "retry_mission" ? "Retry" : "Plan it"}</button>
                    <button className="btn" onClick={() => void a.decideSuggestion(s.id, false)}>Dismiss</button>
                  </div>
                </div>
              ))}
              {!a.suggestions.length && <div className="text-xs text-slate-500">Nothing to suggest right now. AURA reviews once a day while it runs.</div>}
            </div>
          </Card>
          <Card title="Last 8 weeks">
            <div className="grid grid-cols-2 gap-5">
              <Bars weeks={weeks} field="missions_completed" color="#38cfff" label="Missions completed" />
              <Bars weeks={weeks} field="tasks_done" color="#34d399" label="Tasks done" />
              <Bars weeks={weeks} field="conversations" color="#8b5cf6" label="Conversations" />
              <Bars weeks={weeks} field="approvals" color="#e25cff" label="Approvals decided" />
            </div>
            <div className="mt-4 text-xs text-slate-400">
              Mission success rate: {rate.length ? rate.map((w) => `${Math.round((w.success_rate ?? 0) * 100)}%`).join(" → ") : "no finished missions yet"}
            </div>
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Agents you lean on (8 weeks)">
            {ev?.agents.length ? ev.agents.map((x) => (
              <div key={x.agent_id} className="flex justify-between text-xs text-slate-300"><span>{a.agents.find((g) => g.id === x.agent_id)?.name ?? x.agent_id}</span><span>{x.n}</span></div>
            )) : <div className="text-xs text-slate-500">No replies yet.</div>}
          </Card>
          <Card title="Skills">
            {ev?.skills.length ? ev.skills.map((s) => (
              <div key={s.name} className="flex justify-between text-xs text-slate-300"><span>{s.name}</span><span>{s.successes}/{s.runs}</span></div>
            )) : <div className="text-xs text-slate-500">No skills yet.</div>}
          </Card>
          <Card title="Decided suggestions">
            {history.slice(0, 10).map((s) => (
              <div key={s.id} className="truncate text-xs text-slate-400">{s.status === "accepted" ? "✓" : "✕"} {s.title}</div>
            ))}
            {!history.length && <div className="text-xs text-slate-500">None yet.</div>}
          </Card>
        </div>
      </div>
    </Workspace>
  );
}
