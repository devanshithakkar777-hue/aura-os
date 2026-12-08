import { useEffect, useState } from "react";
import { Card } from "../components/Workspace";
import { api, type RecAnswer, type Recording, type RecordingDraft, type RecordingTest } from "../lib/api";

/** Learn a skill by demonstration: record actions done through AURA, answer what should change per
 *  run, test (dry run, nothing executes), save. */
export function SkillRecorder({ onSaved }: { onSaved: () => void }) {
  const [rec, setRec] = useState<Recording | null>(null);
  const [name, setName] = useState("");
  const [draft, setDraft] = useState<RecordingDraft | null>(null);
  const [ans, setAns] = useState<Record<string, RecAnswer>>({});
  const [test, setTest] = useState<RecordingTest | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.recordingActive().then((r) => setRec(r.recording)).catch(() => undefined); }, []);
  const guard = async (fn: () => Promise<void>) => { setErr(""); try { await fn(); } catch (e) { setErr((e as Error).message); } };
  const answers = () => Object.values(ans);
  const reset = () => { setRec(null); setDraft(null); setAns({}); setTest(null); setName(""); };

  return (
    <Card title="Teach AURA by doing">
      <div className="space-y-2 text-xs">
        {!rec && !draft && (
          <>
            <div className="text-slate-400">Start recording, then do the task through AURA (chat, Tools or Integrations). AURA only sees actions that pass its own permission checks. Nothing else on your PC is watched.</div>
            <div className="flex gap-2">
              <input className="input flex-1" placeholder="Skill name, e.g. Daily standup note" value={name} onChange={(e) => setName(e.target.value)} />
              <button className="btn" disabled={name.trim().length < 3} onClick={() => void guard(async () => setRec(await api.startRecording(name.trim())))}>Record</button>
            </div>
          </>
        )}
        {rec && !draft && (
          <div className="space-y-2">
            <div className="text-rose-300"><span className="animate-pulse">●</span> Recording “{rec.name}” since {new Date(rec.started_at).toLocaleTimeString()}</div>
            <div className="flex gap-2">
              <button className="btn" onClick={() => void guard(async () => { const d = await api.stopRecording(rec.id); setDraft(d); setName(d.recording.name);
                setAns(Object.fromEntries(d.questions.map((q) => [q.id, { question_id: q.id, choice: "param", param: q.suggested_param } as RecAnswer]))); })}>Stop and build workflow</button>
              <button className="btn" onClick={() => void guard(async () => { await api.discardRecording(rec.id); reset(); })}>Discard</button>
            </div>
          </div>
        )}
        {draft && (
          <div className="space-y-2">
            {draft.problems.map((p) => <div key={p} className="text-amber-300">{p}</div>)}
            <ol className="list-decimal space-y-0.5 pl-4 text-slate-300">{draft.steps.map((s) => <li key={s.idx}>{s.title} <span className="text-slate-500">({s.agent_id})</span></li>)}</ol>
            {draft.questions.map((q) => (
              <div key={q.id} className="rounded-lg border border-white/10 p-2">
                <div className="text-slate-300">{q.question}</div>
                <div className="mt-1 flex items-center gap-2">
                  <label><input type="radio" checked={ans[q.id]?.choice === "fixed"} onChange={() => setAns({ ...ans, [q.id]: { question_id: q.id, choice: "fixed" } })} /> Keep</label>
                  <label><input type="radio" checked={ans[q.id]?.choice === "param"} onChange={() => setAns({ ...ans, [q.id]: { question_id: q.id, choice: "param", param: q.suggested_param } })} /> Ask each run as</label>
                  <input className="input w-32" disabled={ans[q.id]?.choice !== "param"} value={ans[q.id]?.param ?? ""} onChange={(e) => setAns({ ...ans, [q.id]: { question_id: q.id, choice: "param", param: e.target.value } })} />
                </div>
              </div>
            ))}
            {!!draft.steps.length && <button className="btn" onClick={() => void guard(async () => setTest(await api.testRecording(draft.recording.id, answers())))}>Test workflow</button>}
            {test && (
              <div className="space-y-0.5">
                <div className={test.ok ? "text-emerald-300" : "text-red-300"}>{test.ok ? "Test passed (dry run, nothing was executed)" : "Test failed"}{test.parameters.length ? ` · parameters: ${test.parameters.join(", ")}` : ""}</div>
                {test.steps.map((s) => <div key={s.step} className={s.ok ? "text-slate-400" : "text-red-300"}>{s.ok ? "✓" : "✕"} {s.step}. {s.tool}: {s.decision === "queue" ? "will ask your approval" : s.decision === "auto" ? "runs automatically" : s.detail}</div>)}
              </div>
            )}
            {test?.ok && (
              <div className="flex gap-2">
                <input className="input flex-1" value={name} onChange={(e) => setName(e.target.value)} />
                <button className="btn" onClick={() => void guard(async () => { await api.saveRecording(draft.recording.id, name, "", answers()); reset(); onSaved(); })}>Save skill</button>
              </div>
            )}
            <button className="text-slate-500 hover:text-white" onClick={() => void guard(async () => { await api.discardRecording(draft.recording.id); reset(); })}>Discard</button>
          </div>
        )}
        {err && <div className="text-red-300">{err}</div>}
      </div>
    </Card>
  );
}
