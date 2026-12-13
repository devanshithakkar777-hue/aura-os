/** Market & World Intelligence API (/api/v1/market). Research and decision support only. */
import { request } from "../lib/api";

export interface Entity { type: string; id: string; match: string }
export interface EventType { driver: string; direction: number; matched: string }
export interface Story {
  id: string; headline: string; first_seen: string; last_seen: string; n_articles: number; n_owners: number;
  status: string; topics: string[]; entities: Entity[]; symbols: string[]; event_types: EventType[]; sentiment: number;
  importance: number; relevance: number; conflicts: string[]; evidence: { status?: string; notes?: string[]; inspected?: Inspected[]; inspection_summary?: string };
}
export interface Inspected { url: string; owner: string; access: string; detail: string; published_at_page?: string | null; date_mismatch?: boolean; paywall_hint?: boolean }
export interface Article { id: string; url: string; title: string; summary: string; source_name: string; domain: string; owner: string; tier: string;
  published_at: string | null; claim_type: string; sentiment: number; syndicated_of: string | null }
export interface StoryDetail extends Story { articles: Article[] }
export interface Feed { id: string; name: string; url: string; kind: string; owner: string; tier: string; region: string; enabled: number;
  builtin: number; last_fetch: string | null; last_status: string | null; last_count: number | null; licence: string }
export interface Follow { id: string; kind: string; value: string }
export interface Instrument { symbol: string; name: string; exchange: string; country: string; currency: string; sector: string; kind: string;
  benchmark: string; coverage: { bars: number; from: string; to: string } | null }
export interface Bar { d: string; open: number | null; high: number | null; low: number | null; close: number; volume: number | null }
export interface Affected { symbol: string; name: string; score: number; lean: string; paths: { why: string; basis: string }[];
  conditions: { return_20d: number | null; volatility_20d: number; vol_elevated: boolean } | null }
export interface Impact { event_types: EventType[]; beneficiaries: Affected[]; negatively_affected: Affected[]; unclear: Affected[];
  historical_comparables: { events: { id: string; headline: string; date: string }[]; reactions: { symbol: string; n_events: number; mean_abnormal_5d: number; share_positive: number }[] };
  scenarios: { name: string; description: string }[]; uncertainties: string[]; disclaimer: string }
export interface Calib { bin: string; n: number; mean_forecast: number; observed_up: number }
export interface ModelMetrics { n: number; directional_accuracy: number; precision_up: number | null; recall_up: number | null; mae: number; rmse: number;
  brier: number; log_loss: number; calibration: Calib[]; ece: number; base_up_rate: number;
  strategy: { total_return: number; sharpe: number | null; max_drawdown: number; buy_hold_return: number; buy_hold_sharpe: number | null; trades: number };
  regimes: Record<string, { n: number; brier?: number; directional_accuracy?: number }> }
export interface Backtest { available: boolean; reason?: string; id?: string; horizon: number; from: string; to: string; oos_from: string; test_n: number;
  chosen_model: string; test: Record<string, ModelMetrics>; skill_earned: boolean; verdict: string;
  brier_improvement_vs_climatology: { mean: number; lo: number; hi: number } | null }
export interface Forecast { available?: boolean; reason?: string; id: string; symbol: string; horizon: number; data_cutoff: string; last_close: number;
  model: string; p_up: number; exp_return: number; q05: number; q50: number; q95: number; vol: number; skill_earned: number | boolean;
  label?: string; price_range?: { low_5pct: number; median: number; high_95pct: number };
  what_could_drive_it_up?: string[]; what_could_drive_it_down?: string[]; created_at?: string;
  outcome_date?: string | null; actual_return?: number | null; up?: number | null; in_range?: number | null; disclaimer?: string }
export interface Scoreboard { forecasts: number; resolved: number; summary: string; brier?: number; climatology_brier?: number;
  directional_accuracy?: number; range_coverage_90?: number; calibration?: Calib[]; chain: { ok: boolean; checked: number } }
export interface Finding { symbol: string; kind: string; as_of: string; significance: number; evidence: string[]; direction: string;
  evidence_quality: string; uncertainty: string; score: number; story_id?: string }
export interface RoleFinding { role: string; role_name: string; claim: string; stance: string; confidence: string; evidence: string[]; refs: { type: string; url?: string }[] }
export interface CompanyReport { symbol: string; name: string; findings: RoleFinding[]; synthesis: RoleFinding & { disagreements: string[]; unknowns: string[]; lean: string }; disclaimer: string }
export interface Why { available: boolean; reason?: string; date: string; change: number; benchmark_change?: number; volume_vs_60d_avg?: number;
  move_in_std?: number; explanations: { factor: string; evidence: string; url?: string; source?: string; verification?: string }[]; conclusion: string }
export interface Briefing { kind: string; generated_at: string; sections: { headline_developments: BriefItem[]; your_follows: BriefItem[]; unconfirmed_watch: BriefItem[];
  market_moves: { symbol: string; date: string; close: number; change: number }[]; forecast_track_record: string; upcoming: string };
  source_health: { enabled_feeds: number; failing: string[]; last_refresh: string | null }; credit: string; disclaimer: string }
export interface BriefItem { id: string; headline: string; status: string; sources: number; topics: string[]; symbols: string[]; first_seen: string }
export interface SectorRow { sector: string; label: string; news_score: number; momentum_6m_median?: number; breadth_above_200d?: number; drivers: string[] }

const j = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });
const q = (o: Record<string, string | number | undefined | null>) =>
  Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");

export const market = {
  stories: (f: { topic?: string; region?: string; entity?: string; status?: string; q?: string; since_hours?: number; limit?: number } = {}) =>
    request<Story[]>(`/market/news?${q({ since_hours: 72, limit: 80, ...f })}`),
  story: (id: string) => request<StoryDetail>(`/market/news/${id}`),
  verify: (id: string) => request<StoryDetail>(`/market/news/${id}/verify`, { method: "POST" }),
  impact: (id: string) => request<Impact>(`/market/news/${id}/impact`),
  refresh: () => request<{ new_articles: number; feeds: { name: string; status: string; items: number }[] }>("/market/news/refresh", j({})),
  feeds: () => request<Feed[]>("/market/feeds"),
  toggleFeed: (id: string, enabled: boolean) => request<Feed>(`/market/feeds/${id}/enabled`, j({ enabled })),
  follows: () => request<Follow[]>("/market/follows"),
  follow: (kind: string, value: string) => request<Follow>("/market/follows", j({ kind, value })),
  unfollow: (id: string) => request<void>(`/market/follows/${id}`, { method: "DELETE" }).catch(() => undefined),
  instruments: () => request<Instrument[]>("/market/instruments"),
  bars: (s: string, start?: string) => request<Bar[]>(`/market/instruments/${encodeURIComponent(s)}/bars?${q({ start })}`),
  importInfo: () => request<{ folder: string; csv_files: string[]; how: string }>("/market/import-folder"),
  importFolder: () => request<{ imported: number; files: { file: string; status: string; symbol?: string; rows?: number; reason?: string }[] }>("/market/import-folder", { method: "POST" }),
  importCsv: (s: string, csv: string) => request<{ rows: number }>(`/market/instruments/${encodeURIComponent(s)}/import`, j({ csv })),
  backtest: (symbol: string, horizon: string) => request<Backtest>("/market/backtests", j({ symbol, horizon })),
  forecast: (symbol: string, horizon: string) => request<Forecast>("/market/forecasts", j({ symbol, horizon })),
  ledger: (symbol?: string) => request<Forecast[]>(`/market/ledger?${q({ symbol, limit: 100 })}`),
  resolve: () => request<{ resolved: number; still_open: number }>("/market/ledger/resolve", { method: "POST" }),
  scoreboard: () => request<Scoreboard>("/market/ledger/scoreboard"),
  opportunities: () => request<{ findings: Finding[]; note: string }>("/market/opportunities"),
  risks: () => request<{ findings: Finding[] }>("/market/risks"),
  briefing: (kind: string) => request<Briefing>(`/market/briefing?kind=${kind}`),
  sectors: () => request<{ sectors: SectorRow[]; limits: string }>("/market/sectors/outlook"),
  company: (s: string) => request<CompanyReport>(`/market/companies/${encodeURIComponent(s)}`),
  why: (s: string) => request<Why>(`/market/companies/${encodeURIComponent(s)}/why`),
  settings: () => request<{ auto_refresh_minutes: number }>("/market/settings"),
  setRefresh: (minutes: number) => request<{ auto_refresh_minutes: number }>("/market/settings", { method: "PUT", body: JSON.stringify({ minutes }) }),
};

export const pct = (x: number | null | undefined, d = 1) => x == null ? "n/a" : `${x >= 0 ? "+" : ""}${(x * 100).toFixed(d)}%`;
export const STATUS: Record<string, { label: string; cls: string }> = {
  verified_official: { label: "Official", cls: "border-emerald-400/40 text-emerald-200" },
  corroborated: { label: "Corroborated", cls: "border-cyan-400/40 text-cyan-200" },
  single_source: { label: "Single source", cls: "border-slate-400/40 text-slate-300" },
  rumour: { label: "Rumour", cls: "border-amber-400/40 text-amber-200" },
  opinion: { label: "Opinion", cls: "border-fuchsia-400/40 text-fuchsia-200" },
  conflicting: { label: "Conflicting", cls: "border-red-400/40 text-red-200" },
};
