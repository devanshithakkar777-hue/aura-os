import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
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
  const [history, setHistory] = useState<Approval[]>([]);
  const [audit, setAudit] = useState<Activity[]>([]);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    api.policies().then(setPolicies).catch(() => undefined);
    api.allApprovals().then(setHistory).catch(() => undefined);
  }, [a.approvals.length]);
  useEffect(() => { api.audit(filter, 300).then(setAudit).catch(() => undefined); }, [filter, a.activity.length]);

  return (
    <Workspace title="Security Centre" subtitle="AURA never grants itself permissions. Every consequential action needs you."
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
          <p className="mt-3 text-[11px] text-slate-500">Policies live in code (backend/approvals/policies.py). Agents cannot change them. Approved actions are recorded; real execution arrives with Milestone 4 tools, each still gated here.</p>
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
            <option value="secret.">Secrets</option><option value="input.">Inputs</option>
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
