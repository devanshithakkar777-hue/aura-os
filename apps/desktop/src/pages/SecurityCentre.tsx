import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { policyData, usePublish } from "../experience/scenes/realms/data";
import { AGENT_COLORS } from "../lib/agentMeta";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Activity, Approval, Policy } from "../lib/types";

const PERM_STYLE: Record<string, string> = {
  automatic: "tool-badge--automatic", approval: "tool-badge--approval", restricted: "tool-badge--restricted", connection: "tool-badge--connection",
};

/** Permission policies, approval history, audit log and the emergency stop. */
export function SecurityCentre() {
  const a = useAura();
  const [policies, setPolicies] = useState<Policy[]>([]);
  usePublish(policyData, policies);
  const [history, setHistory] = useState<Approval[]>([]);
  const [audit, setAudit] = useState<Activity[]>([]);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    api.policies().then(setPolicies).catch(() => undefined);
    api.allApprovals().then(setHistory).catch(() => undefined);
  }, [a.approvals.length]);
  useEffect(() => { api.audit(filter, 300).then(setAudit).catch(() => undefined); }, [filter, a.activity.length]);

  return (
    <Workspace screen="security" title="Security Centre" subtitle="AURA never grants itself permissions. Every consequential action needs you."
      actions={a.halted
        ? <button className="btn" onClick={() => void a.resume()}>Resume actions</button>
        : <button className="btn btn--reject" onClick={() => void a.emergencyStop()}>Emergency stop</button>}>
      <div className="grid grid-cols-3 gap-5">
        <Card title="Permission policy">
          <div className="space-y-1">
            {policies.map((p) => (
              <div key={p.tool} className="flex items-center justify-between text-xs">
                <span className="text-slate-300">{p.label}</span>
                <span className={`tool-badge ${PERM_STYLE[p.permission]}`}>{p.permission}</span>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[11px] text-slate-500">Policies live in code (backend/approvals/policies.py). Agents cannot change them. Approved local tools (files, terminal, web page reads, opening files) run exactly as shown on the card, inside folders you allow. Email, forms, payments and GitHub have no connector, so approving them only records the decision.</p>
        </Card>
        <Card title={`Approvals (${history.length})`}>
          <div className="space-y-2">
            {history.slice(0, 40).map((ap) => (
              <div key={ap.id} className="rounded-lg bg-white/[0.02] p-2 text-xs">
                <div className="flex justify-between">
                  <span style={{ color: AGENT_COLORS[ap.agent_id] }}>{ap.action_type}</span>
                  <span className={ap.status === "pending" ? "text-amber-300" : ap.status === "approved" ? "text-emerald-300" : "text-slate-500"}>{ap.status}</span>
                </div>
                <div className="line-clamp-2 text-slate-400">{ap.summary}</div>
                {ap.execution_status !== "not_executed" && (
                  <details className="mt-1">
                    <summary className={`cursor-pointer text-[10.5px] ${ap.execution_status === "succeeded" ? "text-emerald-300" : ap.execution_status === "failed" ? "text-red-300" : "text-slate-500"}`}>
                      {ap.execution_status === "not_executable" ? "recorded only (no connector)" : `executed: ${ap.execution_status}`}
                    </summary>
                    {ap.result && "output" in ap.result && <pre className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap rounded bg-black/30 p-1.5 font-mono text-[10px] text-slate-300">{String((ap.result as { output?: string }).output || (ap.result as { error?: string }).error || "")}</pre>}
                  </details>
                )}
                {ap.status === "pending" && (
                  <div className="mt-1 flex gap-2">
                    <button className="btn btn--approve" onClick={() => void a.decide(ap.id, "approve")}>Approve</button>
                    <button className="btn btn--reject" onClick={() => void a.decide(ap.id, "reject")}>Reject</button>
                  </div>
                )}
              </div>
            ))}
            {!history.length && <div className="text-xs text-slate-500">No approval requests yet.</div>}
          </div>
        </Card>
        <Card title="Audit log">
          <select className="input mb-2 w-full" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">Everything</option><option value="approval.">Approvals</option><option value="action.">Blocked actions</option>
            <option value="system.">System</option><option value="memory.">Memory</option><option value="profile.">Profile</option>
            <option value="secret.">Secrets</option><option value="tool">Tool runs</option><option value="mission.">Missions</option><option value="input.">Inputs</option>
          </select>
          <div className="space-y-1 font-mono text-[11px]">
            {audit.map((x) => (
              <div key={x.id} className="text-slate-400" title={x.request_id ?? ""}>
                <span className="text-slate-600">{new Date(x.created_at).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span> {x.summary}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </Workspace>
  );
}
