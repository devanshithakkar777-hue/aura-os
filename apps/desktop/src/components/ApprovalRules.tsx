import { useEffect, useState } from "react";
import { api, type ApprovalRule } from "../lib/api";
import { Card } from "./Workspace";

const WORD: Record<string, string> = { ask: "Ask me", auto: "Don't ask", block: "Never" };

/** Approvals by action type: you decide per class; send, publish, purchase, delete and privileged always ask. */
export function ApprovalRules() {
  const [rows, setRows] = useState<ApprovalRule[]>([]);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.approvalRules().then(setRows).catch(() => undefined); }, []);
  const set = async (c: string, v: string) => {
    setErr(null);
    try { setRows(await api.setApprovalRules({ [c]: v })); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <Card title="Approvals by action type">
      <div data-testid="approval-rules" className="space-y-1.5">
        {rows.map((r) => (
          <div key={r.action_class} className="flex items-center justify-between gap-2 text-xs" title={r.tools.join(", ")}>
            <span className="text-slate-300">{r.label}</span>
            <select aria-label={`Rule for ${r.action_class}`} className="input w-28" value={r.rule} disabled={r.options.length < 2}
              onChange={(e) => void set(r.action_class, e.target.value)}>
              {r.options.map((o) => <option key={o} value={o}>{WORD[o]}</option>)}
            </select>
          </div>
        ))}
      </div>
      {err && <div className="mt-2 text-xs text-red-300">{err}</div>}
      <p className="mt-3 text-[11px] text-slate-500">Only you can change these. "Don't ask" is offered only for reading and for writing files (which the Time Machine can undo), and never for high-risk tools. Sending, publishing, buying, deleting and commands always ask.</p>
    </Card>
  );
}
