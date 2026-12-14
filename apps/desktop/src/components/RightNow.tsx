import { useCallback, useEffect, useState } from "react";
import { api, type FocusSession, type FocusStep, type NextAction } from "../lib/api";
import { useAura } from "../lib/store";

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** "What do I do right now?": ONE action, why, and a tiny first step. Plus tiny steps and a focus timer.
 *  Kind wording on purpose: no streaks, no guilt, "not now" is always fine. */
export function RightNow() {
  const a = useAura();
  const [open, setOpen] = useState(false);
  const [act, setAct] = useState<NextAction | null>(null);
  const [skip, setSkip] = useState<string[]>([]);
  const [low, setLow] = useState(false);
  const [steps, setSteps] = useState<FocusStep[] | null>(null);
  const [minutes, setMinutes] = useState(25);
  const [session, setSession] = useState<FocusSession | null>(null);
  const [left, setLeft] = useState(0);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (sk: string[] = skip, lowE = low) => {
    try {
      const n = await api.focusNow(sk, lowE ? "low" : "normal");
      setAct(n);
      setSteps(n.kind === "task" && n.id && n.steps_left ? await api.taskSteps(n.id) : null);
    } catch (e) { setNote((e as Error).message); }
  }, [skip, low]);

  useEffect(() => { api.focusCurrent().then((s) => s && !s.over && setSession(s)).catch(() => undefined); }, []);
  useEffect(() => {
    if (!session) return;
    const end = new Date(session.ends_at).getTime();
    const tick = () => setLeft(Math.max(0, Math.round((end - Date.now()) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [session]);

  const toggle = () => { const o = !open; setOpen(o); if (o) { setSkip([]); setNote(""); void load([]); } };
  const notNow = () => { if (act?.id) { const s = [...skip, act.id]; setSkip(s); void load(s); } };
  const breakDown = async () => {
    if (!act?.id) return;
    setBusy(true);
    try { setSteps(await api.breakdown(act.id)); } catch (e) { setNote((e as Error).message); } finally { setBusy(false); }
  };
  const done = async (st: FocusStep) => {
    const r = await api.stepDone(st.id);
    setNote(r.message);
    if (act?.id) setSteps(await api.taskSteps(act.id));
    if (r.all_done && act?.id) { await api.updateTask(act.id, { status: "done" }); void a.refresh(); void load(); }
  };
  const start = async () => {
    const step = steps?.find((s) => !s.done);
    const s = await api.focusStart(minutes, act?.kind === "task" ? act.id : undefined, step?.id);
    setSession(s); setOpen(false); setNote("");
  };
  const end = async (outcome: "done" | "more_time" | "smaller" | "stopped") => {
    if (!session) return;
    const r = await api.focusEnd(session.id, outcome);
    const again = outcome === "more_time" ? await api.focusStart(session.minutes, session.task_id ?? undefined, session.step_id ?? undefined) : null;
    setSession(again);
    setNote(r.message);
    if (outcome !== "more_time") { setOpen(true); void load([]); }
    void a.refresh();
  };

  const next = steps?.find((s) => !s.done);
  return (
    <>
      <button onClick={toggle} className={`chip ${open ? "chip--live" : ""}`} title="What do I do right now?" data-testid="right-now">
        ◎ Right now
      </button>
      {session && (
        <div className="holo fixed left-1/2 top-16 z-40 w-[min(460px,92vw)] -translate-x-1/2 rounded-2xl p-4 text-center" data-testid="focus-timer">
          <div className="text-[11px] uppercase tracking-[0.25em] text-aura-soft/80">Focus · notifications held</div>
          <div className="mt-1 truncate text-sm text-slate-200">{session.title}</div>
          <div className="my-2 text-4xl font-light tabular-nums text-aura-ink">{mmss(left)}</div>
          {left > 0 ? (
            <button className="pill" onClick={() => void end("stopped")}>Stop early</button>
          ) : (
            <div className="space-y-2">
              <div className="text-sm text-slate-300">Time's up. How did it go?</div>
              <div className="flex flex-wrap justify-center gap-2">
                <button className="btn" onClick={() => void end("done")}>Done</button>
                <button className="pill" onClick={() => void end("more_time")}>Need more time</button>
                <button className="pill" onClick={() => void end("smaller")}>Make it smaller</button>
              </div>
            </div>
          )}
        </div>
      )}
      {open && (
        <div className="holo fixed right-5 top-16 z-40 w-[min(420px,92vw)] space-y-3 rounded-2xl p-4 text-sm" data-testid="right-now-card">
          <div className="flex items-center gap-2">
            <span className="text-[11px] uppercase tracking-[0.25em] text-aura-soft/80">Right now</span>
            <label className="ml-auto flex items-center gap-1 text-xs text-slate-400">
              <input type="checkbox" checked={low} onChange={(e) => { setLow(e.target.checked); void load(skip, e.target.checked); }} /> Low energy
            </label>
            <button className="text-slate-500 hover:text-white" onClick={() => setOpen(false)} aria-label="Close">✕</button>
          </div>
          {!act ? <div className="text-slate-400">Looking…</div> : (
            <>
              <div className="text-lg font-medium text-aura-ink">{act.title}</div>
              <div className="text-slate-400">{act.reason}</div>
              {!steps?.length && (
                <div className="rounded-lg border border-aura-cyan/30 p-2">
                  <div className="text-[11px] uppercase tracking-widest text-aura-cyan/80">First step · {act.first_step.minutes} min</div>
                  <div className="text-slate-200">{act.first_step.title}</div>
                </div>
              )}
              {steps && steps.length > 0 && (
                <ol className="space-y-1">
                  {steps.map((s) => (
                    <li key={s.id} className={`flex items-start gap-2 rounded-md px-1 ${s.id === next?.id ? "bg-aura-cyan/10" : ""}`}>
                      <input type="checkbox" className="mt-1" checked={s.done} disabled={s.done} onChange={() => void done(s)} aria-label={`Done: ${s.title}`} />
                      <span className={s.done ? "text-slate-500 line-through" : "text-slate-200"}>{s.title}</span>
                      <span className="ml-auto shrink-0 text-xs text-slate-500">{s.minutes} min</span>
                    </li>
                  ))}
                </ol>
              )}
              {act.kind === "mission_approval" && <button className="btn" onClick={() => { a.setScreen("missions"); setOpen(false); }}>Open Missions</button>}
              {act.kind === "task" && (
                <div className="flex flex-wrap items-center gap-2">
                  <select className="input w-24" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} aria-label="Focus minutes">
                    {[10, 15, 25, 45].map((m) => <option key={m} value={m}>{m} min</option>)}
                  </select>
                  <button className="btn" onClick={() => void start()}>Start focus</button>
                  {!steps?.length && <button className="pill" disabled={busy} onClick={() => void breakDown()}>{busy ? "Breaking down…" : "Break it down"}</button>}
                  <button className="pill" onClick={notNow}>Not now</button>
                </div>
              )}
            </>
          )}
          {note && <div className="text-aura-soft">{note}</div>}
        </div>
      )}
    </>
  );
}
