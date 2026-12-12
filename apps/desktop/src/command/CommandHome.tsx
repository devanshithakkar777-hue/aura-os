import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { api, type DailyBrief } from "../lib/api";
import { ACTIONS, ACTIVE, greeting } from "./actions";
import { WorldGraph } from "./WorldGraph";
import { AGENT_COLORS, AGENT_GLYPH } from "../lib/agentMeta";
import { useAura } from "../lib/store";
import type { Mission, Screen } from "../lib/types";
import { webglAvailable } from "../components/core/SceneBoundary";

const SEV: Record<string, string> = { action: "text-amber-200 border-amber-400/30", warn: "text-orange-200 border-orange-400/30", info: "text-aura-ink border-aura-line/15" };

export function Stages({ m }: { m: Mission }) {
  return (
    <div className="flex gap-1">
      {m.steps.map((s) => <span key={s.id} title={`${s.idx}. ${s.title}: ${s.status}`} className={`stage stage--${s.status}`} />)}
    </div>
  );
}

/** Command Centre overlay: greeting, insights, missions, Your World, agents and live metrics. */
export function CommandHome() {
  const a = useAura();
  const name = a.overview?.display_name || "";
  const active = a.missions.filter((m) => ACTIVE.has(m.status));
  const open = (s: string) => a.setScreen(s as Screen);
  const lead = a.route?.primary;
  const assist = new Set(a.route?.supporting ?? []);
  const gpu = a.metrics?.gpus[0];
  const [brief, setBrief] = useState<DailyBrief | null>(null);
  useEffect(() => { api.brief().then(setBrief).catch(() => undefined); }, [a.tasks, a.missions]);
  return (
    <>
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}
        className="pointer-events-none absolute left-[216px] right-[332px] top-16 z-10 text-center">
        <h1 className="greeting text-[34px] text-white">{greeting()}{name ? `, ${name}` : ""}</h1>
        <p className="mt-1 text-sm text-aura-soft/60">
          {a.halted ? "Emergency stop is on. Resume from the top bar." : active.length
            ? `${active.length} mission${active.length > 1 ? "s" : ""} in progress. How can I help next?` : "How can I help you today?"}
        </p>
      </motion.div>

      {!webglAvailable() && (
        <div className="absolute left-[216px] right-[332px] top-44 z-10 flex flex-wrap justify-center gap-3">
          {ACTIONS.map((x) => (
            <button key={x.kind} className="holo-card" onClick={() => a.setComposer({ kind: x.kind, objective: "" })}>
              <div className="icon">{x.icon}</div><div className="mt-3 font-semibold">{x.label}</div>
              <div className="mt-1 text-[10.5px] text-aura-ink/60">{x.hint}</div>
            </button>
          ))}
        </div>
      )}

      <aside className="absolute right-4 top-16 bottom-[212px] z-10 flex w-[312px] flex-col gap-3">
        <section className="glass panel p-3">
          {brief && brief.top_three.length > 0 && (
            <div className="mb-2" data-testid="top-three">
              <div className="panel-title">Your top three <span className="text-aura-soft/50">one at a time</span></div>
              <ol className="space-y-1">
                {brief.top_three.map((t, i) => (
                  <li key={t.id ?? i} className="rounded-lg border border-aura-cyan/20 bg-aura-cyan/[0.04] px-2.5 py-1.5"
                    title={`${t.reason} First step (${t.first_step.minutes} min): ${t.first_step.title}`}>
                    <div className="truncate text-[12.5px] text-aura-ink">{i + 1}. {t.title}</div>
                    <div className="truncate text-[10.5px] text-slate-400">{t.first_step.minutes} min: {t.first_step.title}</div>
                  </li>
                ))}
              </ol>
            </div>
          )}
          <div className="panel-title">Today's insights <span className="text-aura-soft/50">{new Date().toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" })}</span></div>
          <div className="space-y-1.5">
            {(a.overview?.insights ?? []).slice(0, a.suggestions.length ? 3 : 4).map((i) => (
              <button key={i.id} onClick={() => open(i.target)} className={`block w-full rounded-lg border bg-white/[0.02] px-2.5 py-1.5 text-left hover:bg-white/5 ${SEV[i.severity]}`}>
                <div className="text-[12.5px]">{i.title}</div>
                <div className="truncate text-[10.5px] text-slate-400" title={i.detail}>{i.detail}</div>
              </button>
            ))}
            {a.suggestions.slice(0, 1).map((sg) => (
              <div key={sg.id} className="rounded-lg border border-aura-pink/25 bg-aura-pink/[0.04] px-2.5 py-1.5">
                <div className="flex items-center gap-1.5 text-[12.5px]"><span className="text-aura-pink">☾</span><span className="truncate" title={sg.reason}>{sg.title}</span></div>
                <div className="mt-1 flex gap-2 text-[10.5px]">
                  <button className="text-aura-soft hover:text-white" onClick={() => void a.decideSuggestion(sg.id, true)}>Do it</button>
                  {(sg.action as { snooze?: boolean; task_id?: string }).snooze ? (
                    <button className="text-slate-500 hover:text-white" title="No pressure: AURA checks back in 3 hours"
                      onClick={() => { const tid = (sg.action as { task_id?: string }).task_id; if (tid) void api.snoozeTask(tid, 3); void a.decideSuggestion(sg.id, false); }}>Snooze 3h</button>
                  ) : (
                    <button className="text-slate-500 hover:text-white" onClick={() => void a.decideSuggestion(sg.id, false)}>Dismiss</button>
                  )}
                  <button className="ml-auto text-slate-500 hover:text-white" onClick={() => open("evolution")}>All</button>
                </div>
              </div>
            ))}
            {!a.overview && <div className="text-xs text-slate-500">Loading…</div>}
          </div>
        </section>
        <section className="glass panel min-h-0 flex-1 overflow-y-auto p-3">
          <div className="panel-title">Ongoing missions <button className="text-aura-soft/70 hover:text-aura-ink" onClick={() => open("missions")}>View all</button></div>
          <div className="space-y-2">
            {active.slice(0, 4).map((m) => (
              <button key={m.id} onClick={() => { a.setFocusMission(m.id); open("missions"); }} className="block w-full text-left">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[12.5px] text-slate-200">{m.title}</span>
                  <span className={`status-pill status-pill--${m.status}`}>{m.status === "awaiting_approval" ? "approve" : m.status}</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <div className="h-1 flex-1 rounded-full bg-white/10"><div className="h-full rounded-full bg-aura-cyan" style={{ width: `${Math.round(m.progress * 100)}%` }} /></div>
                  <span className="text-[10px] text-slate-400">{Math.round(m.progress * 100)}%</span>
                </div>
              </button>
            ))}
            {!active.length && <div className="text-xs text-slate-500">No missions running. Pick a card around the orb to start one.</div>}
          </div>
        </section>
        <section className="glass panel p-3">
          <div className="panel-title">Your world <span className="text-aura-soft/50">{a.overview ? a.overview.nodes.filter((n) => n.connected).length : 0} nodes</span></div>
          <WorldGraph data={a.overview} onOpen={open} />
        </section>
      </aside>

      <section className="absolute bottom-[104px] left-[216px] right-4 z-10 grid h-[100px] grid-cols-[1.25fr_1.25fr_0.8fr] gap-3">
        <div className="glass panel overflow-hidden p-3">
          <div className="panel-title">Specialist agents <button className="text-aura-soft/70 hover:text-aura-ink" onClick={() => open("agents")}>Agent Studio ›</button></div>
          <div className="flex flex-wrap gap-1">
            {a.agents.map((ag) => (
              <button key={ag.id} title={`${ag.name}${lead === ag.id ? " (leading)" : assist.has(ag.id) ? " (assisting)" : ""}`}
                onClick={() => { a.setSelectedAgent(ag.id); open("agents"); }}
                className={`glyph !h-[26px] !w-[26px] shrink-0 !rounded-lg !text-[9px] transition ${lead === ag.id ? "scale-110" : ""}`}
                style={{ color: AGENT_COLORS[ag.id], borderColor: AGENT_COLORS[ag.id],
                  boxShadow: lead === ag.id ? `0 0 16px ${AGENT_COLORS[ag.id]}` : assist.has(ag.id) ? `0 0 8px ${AGENT_COLORS[ag.id]}` : undefined,
                  opacity: lead && lead !== ag.id && !assist.has(ag.id) ? 0.45 : 1 }}>
                {AGENT_GLYPH[ag.id]}
              </button>
            ))}
          </div>
        </div>
        <div className="glass panel overflow-hidden p-3">
          <div className="panel-title">Active missions <span className="text-aura-soft/50">{active.length}</span></div>
          {active[0] ? (
            <button className="block w-full text-left" onClick={() => { a.setFocusMission(active[0].id); open("missions"); }}>
              <div className="mb-1.5 flex justify-between text-[12px]"><span className="truncate text-slate-200">{active[0].title}</span>
                <span className="text-slate-400">step {Math.min(active[0].steps.filter((s) => s.status === "done").length + 1, active[0].steps.length)}/{active[0].steps.length}</span></div>
              <Stages m={active[0]} />
              <div className="mt-1 truncate text-[10.5px] text-slate-500">
                {active[0].steps.find((s) => ["running", "waiting", "pending"].includes(s.status))?.title ?? "Verifying"}
              </div>
            </button>
          ) : <div className="text-xs text-slate-500">Stage progress appears here while a mission runs.</div>}
        </div>
        <div className="glass panel p-3">
          <div className="panel-title">System <button className="text-aura-soft/70 hover:text-aura-ink" onClick={() => open("system")}>›</button></div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <Gauge label="CPU" v={a.metrics?.cpu_pct} />
            <Gauge label="GPU" v={gpu?.utilization_pct ?? null} title={gpu ? gpu.name : "No NVIDIA GPU detected"} />
            <Gauge label="RAM" v={a.metrics?.ram_pct} />
          </div>
        </div>
      </section>
    </>
  );
}

function Gauge({ label, v, title }: { label: string; v: number | null | undefined; title?: string }) {
  const pct = v == null ? 0 : Math.min(100, v);
  const c = 2 * Math.PI * 15;
  return (
    <div title={title}>
      <svg viewBox="0 0 36 36" className="mx-auto h-10 w-10 -rotate-90">
        <circle cx="18" cy="18" r="15" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="3" />
        <circle cx="18" cy="18" r="15" fill="none" stroke={pct > 85 ? "#fbbf24" : "#4cc9ff"} strokeWidth="3"
          strokeDasharray={`${(pct / 100) * c} ${c}`} strokeLinecap="round" style={{ transition: "stroke-dasharray .6s" }} />
      </svg>
      <div className="-mt-0.5 text-[10px] text-slate-400">{label} {v == null ? "n/a" : `${Math.round(v)}%`}</div>
    </div>
  );
}
