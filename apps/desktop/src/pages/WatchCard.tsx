import { useEffect, useState } from "react";
import { Card } from "../components/Workspace";
import { api, type WatchStatus } from "../lib/api";

/** Background watch: which connected sources AURA checks, quiet hours, daily notification limit. */
export function WatchCard() {
  const [st, setSt] = useState<WatchStatus | null>(null);
  const [senders, setSenders] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => api.watch().then((s) => { setSt(s); setSenders(s.config.important_senders.join(", ")); }).catch(() => undefined);
  useEffect(() => { void load(); }, []);
  if (!st) return null;
  const c = st.config;
  const save = async (patch: Partial<WatchStatus["config"]>) => {
    try { setSt(await api.setWatch({ ...c, ...patch })); setMsg("Saved"); } catch (e) { setMsg((e as Error).message); }
  };
  const src = (id: string) => st.sources.find((s) => s.id === id);

  return (
    <Card title="Background watch">
      <div className="space-y-2 text-xs text-slate-300">
        <div className="text-slate-500">AURA checks only the accounts you connected and switch on here, every {c.interval_minutes} minutes while it runs. It alerts you only for important changes; the rest goes into one daily digest.</div>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={c.github} onChange={(e) => void save({ github: e.target.checked })} />
          GitHub issues and pull requests {src("github")?.connected ? `(${src("github")?.repos?.join(", ") || "no repositories listed"})` : <span className="text-slate-500">(not connected)</span>}
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={c.email} onChange={(e) => void save({ email: e.target.checked })} />
          Inbox, headers only {src("email")?.connected ? "" : <span className="text-slate-500">(not connected)</span>}
        </label>
        {c.email && (
          <input className="input w-full" placeholder="Important senders, comma separated" value={senders}
            onChange={(e) => setSenders(e.target.value)} onBlur={() => void save({ important_senders: senders.split(",").map((x) => x.trim()).filter(Boolean) })} />
        )}
        <div className="flex flex-wrap items-center gap-2">
          Quiet from <input className="input w-14" type="number" min={0} max={23} value={c.quiet_start} onChange={(e) => void save({ quiet_start: Number(e.target.value) })} />
          to <input className="input w-14" type="number" min={0} max={23} value={c.quiet_end} onChange={(e) => void save({ quiet_end: Number(e.target.value) })} />
          · at most <input className="input w-14" type="number" min={0} max={50} value={c.daily_limit} onChange={(e) => void save({ daily_limit: Number(e.target.value) })} /> alerts a day
        </div>
        <div className="flex items-center gap-2">
          <button className="btn" data-testid="watch-check" onClick={() => void api.checkWatch().then((r) => { setMsg(r.errors.length ? r.errors.join("; ") : `${r.new} new · ${r.notified} alerted · ${r.held} saved quietly${r.digest ? " · digest updated" : ""}`); void load(); }).catch((e: Error) => setMsg(e.message))}>Check now</button>
          <span className="text-slate-500">{st.last_check ? `Last check ${new Date(st.last_check).toLocaleString()}` : "Not checked yet"} · {st.notified_today} alerts today{st.quiet_now ? " · quiet hours now" : ""}</span>
        </div>
        {msg && <div className="text-aura-soft">{msg}</div>}
      </div>
    </Card>
  );
}
