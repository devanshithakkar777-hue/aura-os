import { useEffect, useState } from "react";
import { api, type OfflineReport } from "../lib/api";

/** Offline-first badge: shown only without internet; click for which features still work. */
export function OfflineBadge() {
  const [r, setR] = useState<OfflineReport | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () => api.offline().then((x) => alive && setR(x)).catch(() => undefined);
    void load();
    const id = window.setInterval(load, 60_000);
    return () => { alive = false; window.clearInterval(id); };
  }, []);
  if (!r || r.online) return null;
  return (
    <div className="relative">
      <button data-testid="offline-badge" className="chip" onClick={() => setOpen((o) => !o)} title="No internet right now">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />{r.summary}
      </button>
      {open && (
        <div className="glass absolute right-0 top-9 z-30 w-72 rounded-xl p-3 text-xs">
          {r.features.map((f) => (
            <div key={f.id} className={`flex justify-between gap-2 py-0.5 ${f.works ? "text-slate-200" : "text-slate-500"}`}>
              <span>{f.works ? "✓" : "–"} {f.label}</span>{!f.works && <span>{f.reason}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
