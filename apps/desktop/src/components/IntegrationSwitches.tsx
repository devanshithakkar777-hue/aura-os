import { useEffect, useState } from "react";
import { api, type Integration } from "../lib/api";
import { Card } from "./Workspace";

/** Integration Gateway: every outside integration with an on/off switch and its health. */
export function IntegrationSwitches() {
  const [rows, setRows] = useState<Integration[]>([]);
  const load = () => api.integrations().then(setRows).catch(() => undefined);
  useEffect(() => { void load(); }, []);
  return (
    <Card title="Integrations on/off">
      <div data-testid="integrations" className="space-y-1.5 text-xs">
        {rows.map((r) => (
          <label key={r.id} className="flex items-center justify-between gap-2">
            <span className="text-slate-300">{r.label} <span className="text-slate-500">· {r.health}</span></span>
            <input type="checkbox" className="accent-violet-500" checked={r.enabled} aria-label={`Turn ${r.label} on or off`}
              onChange={(e) => void api.setIntegration(r.id, e.target.checked).then(load)} />
          </label>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-slate-500">Off means its tools are refused right away, even inside running missions.</p>
    </Card>
  );
}
