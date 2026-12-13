import { useEffect, useState } from "react";
import { api, type UndoPreview, type UndoResult } from "../lib/api";
import { Card } from "./Workspace";

const VERB = { created: "created", modified: "changed", deleted: "deleted" } as const;

/** Time Machine: what a mission changed on disk, and one button to put it back. */
export function TimeMachineCard({ missionId, active, status }: { missionId: string; active: boolean; status: string }) {
  const [p, setP] = useState<UndoPreview | null>(null);
  const [result, setResult] = useState<UndoResult | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setResult(null); setConfirm(false);
    api.undoPreview(missionId).then(setP).catch(() => setP(null));
  }, [missionId, status]);
  if (!p || (!p.changes.length && !p.not_undoable.length && !result)) return null;
  const undo = async () => {
    setErr(null);
    try { setResult(await api.undoMission(missionId)); setP(await api.undoPreview(missionId)); }
    catch (e) { setErr((e as Error).message); }
    setConfirm(false);
  };
  return (
    <Card title="Time Machine">
      <div data-testid="time-machine" className="space-y-1.5 text-[12px] text-slate-300">
        {p.changes.map((c) => (
          <div key={c.id} className="flex gap-2">
            <span className={p.conflicts.includes(c.id) ? "text-amber-300" : "text-slate-500"}>↺</span>
            <span className="min-w-0 break-all">{VERB[c.action]} <span className="font-mono text-slate-400">{c.path}</span>
              {p.conflicts.includes(c.id) && <span className="text-amber-300"> (you changed it since, so it stays)</span>}</span>
          </div>
        ))}
        {p.not_undoable.map((x, i) => (
          <div key={i} className="text-slate-500">✕ {x.tool}: {x.note}</div>
        ))}
        {result && <div className="text-emerald-300">Undid {result.undone} change(s).{result.failed.length ? ` ${result.failed.length} kept: ${result.failed.map((f) => f.error).join("; ")}` : ""}</div>}
        {err && <div className="text-red-300">{err}</div>}
        {p.changes.length > 0 && !active && (confirm
          ? <div className="flex gap-2 pt-1">
              <button className="btn btn--reject" onClick={() => void undo()}>Yes, undo {p.changes.length} file change(s)</button>
              <button className="btn" onClick={() => setConfirm(false)}>Keep them</button>
            </div>
          : <button className="btn mt-1" onClick={() => setConfirm(true)}>Undo this mission</button>)}
        {active && p.changes.length > 0 && <div className="text-slate-500">Stop the mission to undo it.</div>}
      </div>
    </Card>
  );
}
