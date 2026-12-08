import { useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { MissionKind, Simulation } from "../lib/types";

const KINDS: MissionKind[] = ["general", "research", "build", "create", "automate", "analyze", "plan", "execute", "learn"];
const DECISION: Record<string, { label: string; cls: string }> = {
  model: { label: "model call", cls: "text-aura-cyan" }, auto: { label: "automatic", cls: "text-aura-ok" },
  queue: { label: "needs your approval", cls: "text-amber-300" }, denied: { label: "would be blocked", cls: "text-red-300" },
  needs_connection: { label: "needs an account connection", cls: "text-red-300" },
};

/** Simulation Lab: plan a mission and see every step, approval and risk before anything runs. */
export function SimulationLab() {
  const a = useAura();
  const [objective, setObjective] = useState("");
  const [kind, setKind] = useState<MissionKind>("general");
  const [checkpoint, setCheckpoint] = useState(true);
  const [sim, setSim] = useState<Simulation | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const run = async () => {
    setBusy(true); setErr("");
    try { setSim(await api.simulate(objective, kind, checkpoint)); } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };
  const start = async () => {
    if (!sim) return;
    try { const m = await api.startSimulated(sim, checkpoint); a.setFocusMission(m.id); a.setScreen("missions"); void a.refresh(); }
    catch (e) { setErr((e as Error).message); }
  };
  const mins = (s: number | null) => s == null ? null : s < 90 ? `${s}s` : `${Math.round(s / 60)} min`;

  return (
    <Workspace title="Simulation Lab" subtitle="A dry run: AURA plans the mission and shows what would happen. Nothing runs, nothing is saved.">
      <div className="space-y-4">
        <Card>
          <div className="flex gap-2">
            <input className="input flex-1" value={objective} onChange={(e) => setObjective(e.target.value)}
              placeholder="e.g. Research part-time data internships in Pune and draft an application plan" />
            <select className="input w-32" value={kind} onChange={(e) => setKind(e.target.value as MissionKind)}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            <label className="flex items-center gap-1.5 text-xs text-slate-400"><input type="checkbox" checked={checkpoint} onChange={(e) => setCheckpoint(e.target.checked)} />checkpoint</label>
            <button className="btn" disabled={busy || objective.trim().length < 5} onClick={() => void run()}>{busy ? "Planning…" : "Simulate"}</button>
          </div>
          {err && <div className="mt-2 text-xs text-red-300">{err}</div>}
        </Card>
        {sim && (
          <div className="grid grid-cols-[1fr_340px] gap-5">
            <Card title={`${sim.plan.title} · ${sim.kind}`}>
              <div className="mb-2 text-[11px] text-slate-500">Planned by {sim.plan.planner}</div>
              <ol className="space-y-2">
                {sim.steps.map((s) => (
                  <li key={s.idx} className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
                    <div className="flex items-center gap-2 text-sm text-slate-100"><span className="text-slate-500">{s.idx}.</span>{s.title}</div>
                    <div className="mt-1 flex flex-wrap gap-3 text-[11px]">
                      <span className="text-slate-400">{s.agent}</span><span className="text-slate-500">{s.kind}</span>
                      {s.tool && <span className="tool-badge border-aura-line/20 text-aura-ink">{s.tool}</span>}
                      {s.decision && <span className={DECISION[s.decision]?.cls}>{DECISION[s.decision]?.label ?? s.decision}</span>}
                      {s.risk !== "none" && <span className={`risk risk--${s.risk}`}>{s.risk}</span>}
                    </div>
                    {s.tool && <div className="mt-1 truncate font-mono text-[10.5px] text-slate-500">{JSON.stringify(s.arguments)}</div>}
                  </li>
                ))}
              </ol>
            </Card>
            <div className="space-y-4">
              <Card title="If you run it">
                <div className="space-y-1 text-xs text-slate-300">
                  <div>Approvals you'll be asked for: <b className="text-white">{sim.approvals_needed}</b></div>
                  <div>Model calls: <b className="text-white">{sim.estimated_model_calls}</b></div>
                  <div>Typical time: {sim.estimate.samples ? <b className="text-white">{mins(sim.estimate.median_seconds)} (from {sim.estimate.samples} past {sim.kind} missions)</b> : <span className="text-slate-500">no past {sim.kind} missions to estimate from</span>}</div>
                  <div>Past success rate: {sim.estimate.past_success_rate != null ? `${Math.round(sim.estimate.past_success_rate * 100)}%` : <span className="text-slate-500">n/a</span>}</div>
                </div>
                <button className="btn mt-3 w-full" onClick={() => void start()}>Start this exact plan</button>
              </Card>
              <Card title="Risks">
                {sim.risks.length ? <ul className="list-disc space-y-1 pl-4 text-xs text-amber-200/90">{sim.risks.map((r) => <li key={r}>{r}</li>)}</ul>
                  : <div className="text-xs text-slate-500">None found.</div>}
              </Card>
              <Card title="Done means">
                <ul className="list-disc space-y-1 pl-4 text-xs text-slate-300">{sim.acceptance.map((c) => <li key={c.id}>{c.description}</li>)}</ul>
              </Card>
            </div>
          </div>
        )}
      </div>
    </Workspace>
  );
}
