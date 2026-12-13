import { useEffect, useMemo, useState } from "react";
import { Card, Meter, Workspace } from "../components/Workspace";
import { systemData, usePublish } from "../experience/scenes/realms/data";
import { api } from "../lib/api";
import type { ComponentsHealth, Metrics } from "../lib/types";

/** Live resource usage (measured, never assumed) and component health. */
export function SystemMonitor() {
  const [m, setM] = useState<Metrics | null>(null);
  const [h, setH] = useState<ComponentsHealth | null>(null);
  const published = useMemo(() => ({ metrics: m, health: h }), [m, h]);
  usePublish(systemData, published);
  useEffect(() => {
    const tick = () => { api.metrics().then(setM).catch(() => undefined); api.components().then(setH).catch(() => undefined); };
    tick();
    const id = window.setInterval(tick, 3000);
    return () => window.clearInterval(id);
  }, []);
  return (
    <Workspace screen="system" title="System Monitor" subtitle={m ? `${m.hardware.os} · ${m.hardware.cpu_cores} cores / ${m.hardware.cpu_threads} threads · ${m.hardware.ram_total_gb} GB RAM` : "Measuring…"}>
      {m && (
        <div className="grid grid-cols-3 gap-5">
          <Card title="Compute">
            <div className="space-y-3">
              <Meter label="CPU" value={m.cpu_pct} />
              <Meter label="RAM" value={m.ram_used_gb} max={m.hardware.ram_total_gb} unit=" GB" warn={90} />
              <Meter label="Disk used" value={Math.round((m.disk_total_gb - m.disk_free_gb) * 10) / 10} max={m.disk_total_gb} unit=" GB" warn={90} />
              <div className="text-xs text-slate-400">AURA backend memory: {m.backend_rss_mb} MB · {m.disk_free_gb} GB free</div>
            </div>
          </Card>
          <Card title="GPU">
            {m.gpus.length ? m.gpus.map((g) => (
              <div key={g.name} className="space-y-3">
                <div className="text-sm text-slate-200">{g.name}</div>
                <Meter label="VRAM" value={g.vram_used_mb != null ? Math.round(g.vram_used_mb / 102.4) / 10 : null}
                  max={g.vram_total_mb ? Math.round(g.vram_total_mb / 102.4) / 10 : 0} unit=" GB" />
                <Meter label="Utilisation" value={g.utilization_pct} />
                <div className="text-xs text-slate-400">Temperature: {g.temperature_c ?? "n/a"} °C</div>
              </div>
            )) : <div className="text-sm text-slate-500">No NVIDIA GPU detected (nvidia-smi not found).</div>}
          </Card>
          <Card title={`Components · ${h?.status ?? "…"}`}>
            <div className="space-y-2">
              {h?.components.map((c) => (
                <div key={c.name} className="flex items-start gap-2 text-sm">
                  <span className={c.status === "ok" ? "text-emerald-300" : c.status === "degraded" ? "text-amber-300" : "text-red-400"}>●</span>
                  <div><div className="text-slate-200">{c.name}</div><div className="text-xs text-slate-500">{c.detail}</div></div>
                </div>
              ))}
              {h && <div className="pt-2 text-xs text-slate-500">v{h.version} · schema v{h.schema_version} · up {Math.round(h.uptime_seconds / 60)} min</div>}
            </div>
          </Card>
        </div>
      )}
    </Workspace>
  );
}
