/** Small dependency-free SVG charts for Market Intelligence (real data only; empty state when none). */
import type { Bar, Calib } from "./marketApi";

export function PriceChart({ bars, height = 180, ranges }: { bars: Bar[]; height?: number;
  ranges?: { low: number; mid: number; high: number } }) {
  if (bars.length < 2) return <Empty text="No price history stored yet. Import a CSV in Market Command Centre." />;
  const w = 640, h = height, pad = 28;
  const closes = bars.map((b) => b.close);
  const lo = Math.min(...closes, ranges?.low ?? Infinity), hi = Math.max(...closes, ranges?.high ?? -Infinity);
  const n = bars.length + (ranges ? Math.max(4, Math.round(bars.length * 0.08)) : 0);
  const x = (i: number) => pad + (i / (n - 1)) * (w - pad * 2);
  const y = (v: number) => h - pad - ((v - lo) / (hi - lo || 1)) * (h - pad * 2);
  const d = closes.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(c).toFixed(1)}`).join("");
  const last = bars.length - 1;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label={`Price chart ${bars[0].d} to ${bars[last].d}`}>
      <defs><linearGradient id="pc" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#38cfff" stopOpacity=".35" /><stop offset="1" stopColor="#38cfff" stopOpacity="0" /></linearGradient></defs>
      <path d={`${d}L${x(last)},${h - pad}L${x(0)},${h - pad}Z`} fill="url(#pc)" />
      <path d={d} fill="none" stroke="#38cfff" strokeWidth="1.6" />
      {ranges && <g>
        <polygon points={`${x(last)},${y(closes[last])} ${x(n - 1)},${y(ranges.high)} ${x(n - 1)},${y(ranges.low)}`} fill="#a78bfa" fillOpacity=".18" stroke="#a78bfa" strokeOpacity=".5" />
        <line x1={x(last)} y1={y(closes[last])} x2={x(n - 1)} y2={y(ranges.mid)} stroke="#e25cff" strokeDasharray="4 3" />
      </g>}
      <text x={pad} y={h - 8} fill="#64748b" fontSize="10">{bars[0].d}</text>
      <text x={w - pad} y={h - 8} fill="#64748b" fontSize="10" textAnchor="end">{bars[last].d}</text>
      <text x={pad} y={14} fill="#94a3b8" fontSize="10">{hi.toFixed(2)}</text>
      <text x={pad} y={h - pad + 12} fill="#94a3b8" fontSize="10">{lo.toFixed(2)}</text>
    </svg>
  );
}

export function Spark({ values, up }: { values: number[]; up?: boolean }) {
  if (values.length < 2) return <span className="text-[10px] text-slate-600">no data</span>;
  const lo = Math.min(...values), hi = Math.max(...values);
  const d = values.map((v, i) => `${i ? "L" : "M"}${(i / (values.length - 1)) * 80},${22 - ((v - lo) / (hi - lo || 1)) * 20}`).join("");
  return <svg viewBox="0 0 80 24" className="h-6 w-20"><path d={d} fill="none" stroke={up ? "#34d399" : "#f87171"} strokeWidth="1.4" /></svg>;
}

/** Reliability diagram: forecast probability vs how often the price actually rose. */
export function Reliability({ bins }: { bins: Calib[] }) {
  if (!bins.length) return <Empty text="No calibration data yet." />;
  const s = 200, p = 24;
  const sc = (v: number) => p + v * (s - p * 2);
  return (
    <svg viewBox={`0 0 ${s} ${s}`} className="w-full max-w-[260px]" role="img" aria-label="Calibration: forecast probability against observed frequency">
      <rect x={p} y={p} width={s - p * 2} height={s - p * 2} fill="none" stroke="#334155" />
      <line x1={sc(0)} y1={s - sc(0)} x2={sc(1)} y2={s - sc(1)} stroke="#64748b" strokeDasharray="3 3" />
      {bins.map((b) => <circle key={b.bin} cx={sc(b.mean_forecast)} cy={s - sc(b.observed_up)} r={2 + Math.min(6, Math.sqrt(b.n) / 3)} fill="#38cfff" fillOpacity=".7" />)}
      <text x={s / 2} y={s - 4} fill="#94a3b8" fontSize="9" textAnchor="middle">forecast P(rise)</text>
      <text x={8} y={s / 2} fill="#94a3b8" fontSize="9" transform={`rotate(-90 8 ${s / 2})`} textAnchor="middle">observed</text>
    </svg>
  );
}

export function ProbBar({ p }: { p: number }) {
  return (
    <div className="flex h-6 overflow-hidden rounded-lg text-[11px] font-medium" role="img" aria-label={`Probability of rise ${Math.round(p * 100)}%`}>
      <div className="flex items-center justify-center bg-emerald-400/30 text-emerald-100" style={{ width: `${p * 100}%` }}>{Math.round(p * 100)}% rise</div>
      <div className="flex flex-1 items-center justify-center bg-red-400/25 text-red-100">{Math.round((1 - p) * 100)}% fall</div>
    </div>
  );
}

export function Empty({ text }: { text: string }) {
  return <div className="rounded-xl border border-dashed border-white/10 p-4 text-center text-xs text-slate-500">{text}</div>;
}
