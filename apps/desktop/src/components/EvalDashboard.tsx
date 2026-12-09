import { useEffect, useState } from "react";
import { api, type EvalDashboard as Dash } from "../lib/api";
import { Card } from "./Workspace";

const SUITE_LABEL: Record<string, string> = {
  missions: "Missions", answer_quality: "Answer quality", research_quality: "Research quality",
  market: "Market forecasts", samarthya: "Samarthya", performance: "Speed and energy",
};

const RATE = /rate|precision|recall|accuracy|coverage|score|share|completeness/i;

function fmt(name: string, v: number | null | undefined) {
  if (v == null) return "—";
  return RATE.test(name) && v >= 0 && v <= 1 ? `${Math.round(v * 1000) / 10}%` : `${Math.round(v * 100) / 100}`;
}

function Spark({ values, good }: { values: number[]; good: boolean }) {
  if (values.length < 2) return null;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 60},${18 - ((v - lo) / span) * 16}`).join(" ");
  return <svg viewBox="0 0 60 20" className="h-5 w-16"><polyline points={pts} fill="none" strokeWidth="1.5"
    stroke={good ? "var(--color-aura-cyan)" : "#fbbf24"} /></svg>;
}

/** Quality over time: results recorded by the eval scripts (laptop runs) plus live mission metrics.
 *  Only measured numbers are shown; a suite with no runs says so. */
export function EvalDashboard() {
  const [d, setD] = useState<Dash | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.evalDashboard().then(setD).catch((e) => setErr((e as Error).message)); }, []);
  const suites = d ? Object.entries(d) : [];
  return (
    <Card title="Quality and evals">
      {err && <div className="text-xs text-amber-300">{err}</div>}
      {d && !suites.length && <div className="text-sm text-slate-500">No eval results yet. Run scripts\eval_answers.py or scripts\eval_research.py with --record.</div>}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-3">
        {suites.map(([suite, metrics]) => (
          <div key={suite} className="rounded-lg border border-white/5 p-2">
            <div className="mb-1 text-xs uppercase tracking-widest text-aura-soft/80">{SUITE_LABEL[suite] ?? suite}</div>
            {Object.entries(metrics).map(([name, m]) => name === "_error" ? (
              <div key={name} className="text-xs text-rose-300">Couldn't load: {m.error}</div>
            ) : (
              <div key={name} className="flex items-center gap-2 py-0.5 text-sm">
                <span className="flex-1 truncate text-slate-300" title={name}>{name.replace(/_/g, " ")}</span>
                <Spark values={m.history.map((h) => h.value)} good={m.trend !== "worse"} />
                <span className="w-14 text-right font-medium text-aura-ink">{fmt(name, m.latest)}</span>
                <span className={`w-12 text-right text-[11px] ${m.trend === "better" ? "text-emerald-300" : m.trend === "worse" ? "text-amber-300" : "text-slate-500"}`}>
                  {m.trend === "better" ? "▲ better" : m.trend === "worse" ? "▼ worse" : m.live ? "live" : ""}
                </span>
              </div>
            ))}
          </div>
        ))}
      </div>
    </Card>
  );
}
