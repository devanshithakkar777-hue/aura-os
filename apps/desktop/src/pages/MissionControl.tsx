import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Card, Workspace } from "../components/Workspace";
import { UniverseLayout, ViewToggle, useUniverse } from "../components/UniverseLayout";
import { sceneSelection } from "../experience/scenes/selection";
import { Stages } from "../command/CommandHome";
import { ACTIVE } from "../command/actions";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import { SitePreview } from "./SitePreview";
import type { Mission, MissionEvent } from "../lib/types";

const STEP_ICON: Record<string, string> = { done: "✓", running: "◌", waiting: "⏸", failed: "✕", blocked: "⛔", skipped: "–", pending: "○" };

/** Mission Control: every mission with its plan, live step progress, deliverables, events and receipt. */
export function MissionControl() {
  const a = useAura();
  const universe = useUniverse("missions");
  const pickedStep = useSyncExternalStore(sceneSelection.subscribe, sceneSelection.getStep);
  const stepRefs = useRef<Record<string, HTMLLIElement | null>>({});
  useEffect(() => { if (pickedStep) stepRefs.current[pickedStep]?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [pickedStep]);
  const [filter, setFilter] = useState<"all" | "active" | "done">("all");
  const selectedId = a.focusMission ?? a.missions[0]?.id ?? null;
  const [detail, setDetail] = useState<Mission | null>(null);
  const [events, setEvents] = useState<MissionEvent[]>([]);
  const [file, setFile] = useState<{ name: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const live = a.missions.find((m) => m.id === selectedId);

  useEffect(() => {
    if (!selectedId) { setDetail(null); return; }
    let alive = true;
    const load = () => {
      api.mission(selectedId).then((m) => alive && setDetail(m)).catch(() => undefined);
      api.missionEvents(selectedId).then((e) => alive && setEvents(e)).catch(() => undefined);
    };
    load();
    const id = window.setInterval(load, live && ACTIVE.has(live.status) ? 1500 : 6000);
    return () => { alive = false; window.clearInterval(id); };
  }, [selectedId, live?.status, live?.progress]);
  useEffect(() => setFile(null), [selectedId]);

  const list = a.missions.filter((m) => filter === "all" || (filter === "active" ? ACTIVE.has(m.status) : !ACTIVE.has(m.status)));
  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); } catch (e) { setError((e as Error).message); }
    void a.refresh();
  };
  const m = detail;
  const gate = m?.steps.find((s) => s.status === "waiting" && s.approval_id);
  const receipt = m?.receipt as undefined | { criteria?: { id: string; description: string; passed: boolean; detail: string }[];
    duration_seconds?: number; model_usage?: Record<string, number>; external_actions?: string; failures?: string[]; deliverable?: string | null;
    tests?: { tool: string; ok: boolean; summary: string }[] };

  const subtitle = "Plan → steps with agents → checkpoints → verification → receipt. Deliverables stay in each mission's folder.";
  const actions = <>
    <button className="btn" onClick={() => a.setComposer({ kind: "general", objective: "" })}>New mission</button>
    <ViewToggle screen="missions" />
  </>;
  const listView = (
        <div className="flex min-h-0 flex-col">
      <div className="mb-2 flex gap-1">
        {(["all", "active", "done"] as const).map((f) => (
          <button key={f} onClick={() => setFilter(f)} className={`pill ${filter === f ? "pill--on" : ""}`}>{f}</button>
        ))}
      </div>
      <div className="min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
        {list.map((x) => (
          <button key={x.id} onClick={() => a.setFocusMission(x.id)}
            className={`block w-full rounded-xl border px-3 py-2 text-left transition ${x.id === selectedId ? "border-aura-line/40 bg-aura-violet/10" : "border-white/5 bg-white/[0.02] hover:bg-white/5"}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-[13px]">{x.title}</span>
              <span className={`status-pill status-pill--${x.status}`}>{x.status.replace("_", " ")}</span>
            </div>
            <div className="mt-1.5"><Stages m={x} /></div>
            <div className="mt-1 text-[10px] text-slate-500">{x.kind} · {new Date(x.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</div>
          </button>
        ))}
        {!list.length && <div className="text-xs text-slate-500">No missions yet. Start one from a card on the Command Centre or with “New mission”.</div>}
      </div>
    </div>

  );
  const detailView = m ? (
          <div className="min-h-0 min-w-0 space-y-4 overflow-y-auto pr-1">
            <div className={`flex items-start justify-between gap-4 ${universe.on ? "flex-col" : ""}`}>
              <div>
                <h2 className="text-lg text-white">{m.title}</h2>
                <p className="mt-1 max-w-3xl text-xs text-slate-400">{m.objective}</p>
                <p className="mt-1 text-[11px] text-slate-500">Planner: {String(m.plan.planner ?? "")} · folder: <span className="break-all font-mono">{m.workspace_dir}</span></p>
              </div>
              <div className="flex shrink-0 gap-2">
                {gate && <>
                  <button className="btn btn--approve" onClick={() => void act(() => api.approve(gate.approval_id!))}>Approve checkpoint</button>
                  <button className="btn btn--reject" onClick={() => void act(() => api.reject(gate.approval_id!, "Rejected in Mission Control"))}>Reject</button>
                </>}
                {ACTIVE.has(m.status) && <button className="btn btn--reject" onClick={() => void act(() => api.cancelMission(m.id))}>Cancel</button>}
                {["failed", "blocked", "partial", "paused"].includes(m.status) && <button className="btn" onClick={() => void act(() => api.retryMission(m.id))}>Retry</button>}
              </div>
            </div>
            {error && <div className="text-xs text-red-300">{error}</div>}
            {m.error && <div className="rounded-lg border border-amber-400/30 bg-amber-400/10 p-2 text-xs text-amber-100">{m.error}</div>}

            <div className={`grid grid-cols-1 gap-4 ${universe.on ? "" : "2xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]"}`}>
              <Card title={`Steps · ${Math.round(m.progress * 100)}%`}>
                <ol className="space-y-2">
                  {m.steps.map((s) => (
                    <li key={s.id} ref={(el) => { stepRefs.current[s.id] = el; }} onClick={() => sceneSelection.setStep(s.id === pickedStep ? null : s.id)}
                      className={`flex cursor-default gap-3 rounded-lg p-1 ${pickedStep === s.id ? "step-hl" : ""}`} data-testid={`step-${s.idx}`}>
                      <span className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full border text-[11px] ${s.status === "done" ? "border-aura-line/60 text-aura-soft" : s.status === "running" ? "border-amber-400/70 text-amber-200 animate-pulse" : s.status === "failed" || s.status === "blocked" ? "border-red-400/60 text-red-200" : "border-white/15 text-slate-500"}`}>
                        {STEP_ICON[s.status]}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="text-[13px] text-slate-200">{s.idx}. {s.title}</div>
                        <div className="flex flex-wrap gap-2 text-[10.5px] text-slate-500">
                          <span style={{ color: AGENT_COLORS[s.agent_id] }}>{s.agent_id}</span><span>{s.kind}</span>
                          {s.attempts > 1 && <span>{s.attempts} attempts</span>}
                          {s.provider && <span>{s.provider}</span>}
                          {s.artifact && <button className="text-aura-soft hover:underline" onClick={() => api.missionFile(m.id, s.artifact!).then((text) => setFile({ name: s.artifact!, text }))}>{s.artifact}</button>}
                        </div>
                        {s.error && <div className="mt-0.5 text-[11px] text-red-300/90">{s.error}</div>}
                      </div>
                    </li>
                  ))}
                </ol>
              </Card>
              <Card title="Outcome contract">
                <ul className="space-y-1.5 text-[12px]">
                  {((receipt?.criteria?.length ? receipt.criteria : (m.plan.acceptance as { id: string; description: string }[] | undefined)?.map((c) => ({ ...c, passed: undefined as boolean | undefined, detail: "not checked yet" }))) ?? []).map((c) => (
                    <li key={c.id} className="flex gap-2">
                      <span className={c.passed === undefined ? "text-slate-500" : c.passed ? "text-emerald-300" : "text-red-300"}>{c.passed === undefined ? "○" : c.passed ? "✓" : "✕"}</span>
                      <span className="min-w-0 break-words text-slate-300">{c.description} <span className="text-slate-500">({c.detail})</span></span>
                    </li>
                  ))}
                </ul>
                {receipt?.duration_seconds !== undefined && (
                  <div className="mt-3 space-y-0.5 border-t border-white/5 pt-2 text-[11px] text-slate-400">
                    <div>Receipt: <b className="text-slate-200">{m.status}</b> in {receipt.duration_seconds}s</div>
                    <div>Models: {Object.entries(receipt.model_usage ?? {}).map(([k, v]) => `${k} ×${v}`).join(", ") || "none"}</div>
                    <div>External actions: {receipt.external_actions}</div>
                    {receipt.tests?.map((t, i) => <div key={i} className={t.ok ? "text-emerald-300/90" : "text-red-300"}>{t.ok ? "PASS" : "FAIL"} {t.tool}: {t.summary}</div>)}
                    {receipt.deliverable && <button className="mr-3 text-aura-soft hover:underline" onClick={() => api.missionFile(m.id, receipt.deliverable!).then((text) => setFile({ name: receipt.deliverable!, text }))}>Open final deliverable</button>}
                    <button className="text-aura-soft hover:underline" onClick={() => api.missionFile(m.id, "RECEIPT.md").then((text) => setFile({ name: "RECEIPT.md", text }))}>Open RECEIPT.md</button>
                  </div>
                )}
              </Card>
            </div>

            <SitePreview missionId={m.id} status={`${m.status}:${m.progress}`} />
            {file && (
              <Card title={file.name}>
                <button className="float-right text-xs text-slate-500 hover:text-white" onClick={() => setFile(null)}>Close</button>
                <pre className="md-view max-h-[360px] overflow-y-auto">{file.text}</pre>
              </Card>
            )}
            <Card title="Event log">
              <div className="max-h-48 space-y-0.5 overflow-y-auto font-mono text-[11px]">
                {events.map((e) => (
                  <div key={e.id} className="flex gap-2 text-slate-400">
                    <span className="text-slate-600">{new Date(e.created_at).toLocaleTimeString()}</span>
                    <span className="w-24 shrink-0 text-aura-soft/70">{e.kind}</span><span>{e.message}</span>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        ) : <div className="grid place-items-center text-sm text-slate-500">Select a mission</div>;
  if (universe.on) {
    return <UniverseLayout title="Missions" subtitle="The Operations Universe: every mission on one spiral. Click a mission or a step."
      actions={actions} left={listView} right={detailView} rightLabel="Mission details" />;
  }
  return (
    <Workspace title="Missions" subtitle={subtitle} actions={actions}>
      <div className="grid h-full grid-cols-[280px_minmax(0,1fr)] gap-5">
        {listView}
        {detailView}
      </div>
    </Workspace>
  );
}
