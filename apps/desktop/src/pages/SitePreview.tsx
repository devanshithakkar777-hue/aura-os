import { useEffect, useState } from "react";
import { api, type MissionSite } from "../lib/api";
import { Card } from "../components/Workspace";

/** Preview of a website a mission built: sandboxed frame (no scripts), phone/laptop toggle, the check
 *  results and the screenshots site.check saved as evidence. */
export function SitePreview({ missionId, status }: { missionId: string; status: string }) {
  const [site, setSite] = useState<MissionSite | null>(null);
  const [width, setWidth] = useState<375 | 1280>(375);
  const [shots, setShots] = useState<{ name: string; url: string }[]>([]);
  useEffect(() => {
    let alive = true;
    api.missionSite(missionId).then(async (s) => {
      if (!alive) return;
      setSite(s);
      const urls = await Promise.all((s.screenshots ?? []).map(async (n) => ({ name: n, url: await api.missionEvidence(missionId, n) })));
      if (alive) setShots(urls); else urls.forEach((u) => URL.revokeObjectURL(u.url));
    }).catch(() => undefined);
    return () => { alive = false; };
  }, [missionId, status]);
  useEffect(() => () => shots.forEach((s) => URL.revokeObjectURL(s.url)), [shots]);
  if (!site?.exists) return null;
  const failed = (site.checks ?? []).filter((c) => !c.passed && c.severity === "error").length;

  return (
    <Card title="Website preview">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
        {([375, 1280] as const).map((w) => (
          <button key={w} className={`pill ${width === w ? "pill--on" : ""}`} onClick={() => setWidth(w)}>{w === 375 ? "Phone 375px" : "Laptop 1280px"}</button>
        ))}
        <span className="truncate" title={site.path}>{site.path}</span>
        {site.package && <span className="text-emerald-300">Packaged: site.zip (owner approved)</span>}
      </div>
      <div className="overflow-x-auto rounded-xl border border-white/10 bg-white">
        <iframe title="Website preview" sandbox="" srcDoc={site.html} style={{ width, height: 520, border: 0, display: "block" }} />
      </div>
      {!!site.checks?.length && (
        <ul className="mt-3 space-y-1 text-[11.5px]">
          <li className={failed ? "text-red-300" : "text-emerald-300"}>{failed ? `${failed} check(s) failed` : "All required checks passed"}</li>
          {site.checks.map((c) => (
            <li key={c.check} className="flex gap-2">
              <span className={c.passed ? "text-emerald-300" : c.severity === "error" ? "text-red-300" : "text-amber-300"}>{c.passed ? "✓" : c.severity === "error" ? "✕" : "!"}</span>
              <span className="min-w-0 break-words text-slate-300">{c.check} <span className="text-slate-500">({c.detail})</span></span>
            </li>
          ))}
        </ul>
      )}
      {!!shots.length && (
        <div className="mt-3 flex gap-3 overflow-x-auto">
          {shots.map((s) => (
            <figure key={s.name} className="shrink-0 text-[10.5px] text-slate-500">
              <img src={s.url} alt={`Screenshot ${s.name}`} className="max-h-64 rounded-lg border border-white/10" />
              <figcaption>{s.name}</figcaption>
            </figure>
          ))}
        </div>
      )}
    </Card>
  );
}
