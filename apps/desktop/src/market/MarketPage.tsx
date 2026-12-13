/** AURA Market & World Intelligence: seven views over real, sourced data from /api/v1/market.
 * Research and decision support only: nothing here trades or sends anything except read-only requests
 * to the news sources you enabled. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { useAura } from "../lib/store";
import { Empty, PriceChart, ProbBar, Reliability, Spark } from "./charts";
import { CENTROIDS, Globe, type GlobePoint } from "./Globe";
import {
  market, pct, STATUS, type Backtest, type Bar, type Briefing, type CompanyReport, type Feed, type Finding, type Follow,
  type Forecast, type Impact, type Instrument, type Scoreboard, type SectorRow, type Story, type StoryDetail, type Why,
} from "./marketApi";

type Tab = "global" | "news" | "markets" | "predict" | "company" | "research" | "risk";
const TABS: { id: Tab; label: string }[] = [
  { id: "global", label: "Global Intelligence" }, { id: "news", label: "News Observatory" },
  { id: "markets", label: "Market Command Centre" }, { id: "predict", label: "Predictive Analytics Lab" },
  { id: "company", label: "Company Intelligence" }, { id: "research", label: "Research Workbench" },
  { id: "risk", label: "Risk Observatory" },
];
const HORIZONS = ["1d", "5d", "1m", "3m", "6m", "12m"];
const DISCLAIMER = "Informational research only, not investment advice. Forecasts are probabilistic and can be wrong.";

function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true); setErr("");
    try { setData(await fn()); } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { void load(); }, [load]);
  return { data, err, busy, load, setData };
}

function StatusChip({ s }: { s: string }) {
  const m = STATUS[s] ?? { label: s.replace(/_/g, " "), cls: "border-slate-500/40 text-slate-300" };
  return <span className={`rounded-md border px-1.5 py-0.5 text-[10px] ${m.cls}`}>{m.label}</span>;
}

function Err({ text }: { text: string }) {
  return text ? <div className="rounded-lg border border-red-400/30 bg-red-400/5 p-2 text-xs text-red-200">{text}</div> : null;
}

export function MarketPage() {
  const [tab, setTab] = useState<Tab>("global");
  const [symbol, setSymbol] = useState("NIFTY50");
  const [storyId, setStoryId] = useState<string | null>(null);
  const open = (t: Tab, s?: string) => { if (s) setSymbol(s); setTab(t); };
  return (
    <Workspace title="Market & World Intelligence"
      subtitle="What is happening, why it matters, how similar events played out, and what the data suggests. Every claim is sourced."
      actions={<span className="max-w-xs text-right text-[10px] leading-tight text-slate-500">{DISCLAIMER}</span>}>
      <div role="tablist" aria-label="Market views" className="mb-4 flex flex-wrap gap-1.5">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={`rounded-lg border px-3 py-1.5 text-xs transition ${tab === t.id ? "border-aura-cyan/60 bg-aura-cyan/10 text-white" : "border-aura-line/15 text-slate-400 hover:text-slate-200"}`}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "global" && <GlobalView openStory={(id) => { setStoryId(id); setTab("news"); }} />}
      {tab === "news" && <NewsView storyId={storyId} setStoryId={setStoryId} openCompany={(s) => open("company", s)} />}
      {tab === "markets" && <MarketsView openCompany={(s) => open("company", s)} />}
      {tab === "predict" && <PredictView symbol={symbol} setSymbol={setSymbol} />}
      {tab === "company" && <CompanyView symbol={symbol} setSymbol={setSymbol} />}
      {tab === "research" && <ResearchView />}
      {tab === "risk" && <RiskView openCompany={(s) => open("company", s)} />}
    </Workspace>
  );
}

/* ---------------- A. Global Intelligence ---------------- */
function GlobalView({ openStory }: { openStory: (id: string) => void }) {
  const a = useAura();
  const [country, setCountry] = useState<string | null>(null);
  const [kind, setKind] = useState("morning");
  const [refreshing, setRefreshing] = useState("");
  const stories = useLoad(() => market.stories({ since_hours: 48, min_relevance: 0 } as never), []);
  const brief = useLoad<Briefing>(() => market.briefing(kind), [kind]);
  const points = useMemo<GlobePoint[]>(() => {
    const m = new Map<string, { count: number; tone: number }>();
    for (const s of stories.data ?? []) for (const e of s.entities) if (e.type === "country") {
      const r = m.get(e.id) ?? { count: 0, tone: 0 }; r.count += 1; r.tone += s.sentiment; m.set(e.id, r);
    }
    return [...m].map(([code, r]) => ({ code, count: r.count, tone: r.tone / r.count }));
  }, [stories.data]);
  const shown = (stories.data ?? []).filter((s) => !country || s.entities.some((e) => e.type === "country" && e.id === country));
  const refresh = async () => {
    setRefreshing("Fetching news…");
    try { const r = await market.refresh(); setRefreshing(`${r.new_articles} new articles; ${r.feeds.filter((f) => f.status !== "ok").length} sources failed`); }
    catch (e) { setRefreshing((e as Error).message); }
    void stories.load(); void brief.load();
  };
  return (
    <div className="grid grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] gap-4">
      <Card title="World view, last 48 hours">
        <Globe points={points} selected={country} onSelect={setCountry} still={a.settings.reducedEffects} />
        <div className="mt-2 flex items-center gap-2">
          <button className="btn" onClick={() => void refresh()}>Refresh news</button>
          <span className="text-[11px] text-slate-400">{refreshing}</span>
        </div>
        <Err text={stories.err} />
      </Card>
      <div className="space-y-4">
        <Card title={country ? `Stories mentioning ${CENTROIDS[country]?.[2] ?? country}` : "Most important stories"}>
          {!shown.length && <Empty text="No stories yet. Refresh news to fetch from the enabled sources." />}
          <ul className="max-h-[300px] space-y-1.5 overflow-y-auto pr-1">
            {shown.slice(0, 30).map((s) => (
              <li key={s.id}><button onClick={() => openStory(s.id)} className="w-full rounded-lg p-2 text-left hover:bg-white/[0.04]">
                <div className="text-sm text-slate-100">{s.headline}</div>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[10.5px] text-slate-500">
                  <StatusChip s={s.status} /><span>{s.n_owners} source{s.n_owners === 1 ? "" : "s"}</span>
                  <span>{s.first_seen.slice(0, 16).replace("T", " ")}</span>{s.topics.slice(0, 3).map((t) => <span key={t}>#{t}</span>)}
                </div>
              </button></li>
            ))}
          </ul>
        </Card>
        <Card title="Briefing">
          <div className="mb-2 flex gap-1">{["morning", "midday", "evening"].map((k) => (
            <button key={k} onClick={() => setKind(k)} className={`chip ${k === kind ? "border-aura-cyan/60 text-white" : ""}`}>{k}</button>))}</div>
          <Err text={brief.err} />
          {brief.data && <div className="space-y-2 text-xs">
            <BriefList title="Verified developments" items={brief.data.sections.headline_developments} open={openStory} />
            <BriefList title="What you follow" items={brief.data.sections.your_follows} open={openStory} />
            <BriefList title="Unconfirmed, watch" items={brief.data.sections.unconfirmed_watch} open={openStory} />
            {brief.data.sections.market_moves.length > 0 && <div><div className="text-slate-400">Market moves</div>
              {brief.data.sections.market_moves.map((m) => <div key={m.symbol} className="flex justify-between"><span>{m.symbol} <span className="text-slate-500">{m.date}</span></span>
                <span className={m.change >= 0 ? "text-emerald-300" : "text-red-300"}>{pct(m.change, 2)}</span></div>)}</div>}
            <div className="text-slate-400">{brief.data.sections.forecast_track_record}</div>
            <div className="text-[10px] text-slate-500">Sources: {brief.data.source_health.enabled_feeds} enabled, last refresh {brief.data.source_health.last_refresh?.slice(0, 16).replace("T", " ") ?? "never"}
              {brief.data.source_health.failing.length > 0 && `, failing: ${brief.data.source_health.failing.join(", ")}`}. {brief.data.credit}</div>
          </div>}
        </Card>
      </div>
    </div>
  );
}

function BriefList({ title, items, open }: { title: string; items: Briefing["sections"]["headline_developments"]; open: (id: string) => void }) {
  if (!items.length) return null;
  return <div><div className="text-slate-400">{title}</div>
    <ul className="space-y-0.5">{items.map((i) => <li key={i.id}><button className="text-left text-slate-200 hover:text-white" onClick={() => open(i.id)}>
      • {i.headline} <StatusChip s={i.status} /></button></li>)}</ul></div>;
}

/* ---------------- B. News Observatory ---------------- */
function NewsView({ storyId, setStoryId, openCompany }: { storyId: string | null; setStoryId: (s: string | null) => void; openCompany: (s: string) => void }) {
  const [topic, setTopic] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const list = useLoad(() => market.stories({ topic, status, q, since_hours: 24 * 7 }), [topic, status, q]);
  const topics = useMemo(() => [...new Set((list.data ?? []).flatMap((s) => s.topics))].sort(), [list.data]);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-4">
      <div className="space-y-4">
        <Card title="Stories, last 7 days">
          <div className="mb-2 flex gap-2">
            <input className="input flex-1" placeholder="Search headlines" value={q} onChange={(e) => setQ(e.target.value)} />
            <select className="input w-36" value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Topic">
              <option value="">All topics</option>{topics.map((t) => <option key={t}>{t}</option>)}</select>
            <select className="input w-36" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Verification">
              <option value="">Any status</option>{Object.keys(STATUS).map((s) => <option key={s} value={s}>{STATUS[s].label}</option>)}</select>
          </div>
          <Err text={list.err} />
          {!list.data?.length && !list.busy && <Empty text="No stories match." />}
          <ul className="max-h-[420px] space-y-1 overflow-y-auto pr-1">
            {(list.data ?? []).map((s) => (
              <li key={s.id}><button onClick={() => setStoryId(s.id)} className={`w-full rounded-lg p-2 text-left hover:bg-white/[0.04] ${storyId === s.id ? "bg-white/[0.06]" : ""}`}>
                <div className="text-[13px] text-slate-100">{s.headline}</div>
                <div className="mt-0.5 flex flex-wrap gap-2 text-[10.5px] text-slate-500"><StatusChip s={s.status} />
                  <span>{s.n_owners} independent</span>{s.symbols.slice(0, 4).map((x) => <span key={x} className="text-aura-cyan">{x}</span>)}
                  {s.conflicts.length > 0 && <span className="text-red-300">conflicting reports</span>}</div>
              </button></li>))}
          </ul>
        </Card>
        <FollowsCard />
        <FeedsCard />
      </div>
      {storyId ? <StoryPanel id={storyId} openCompany={openCompany} /> : <Card><Empty text="Pick a story to see its sources, verification, entities and market impact." /></Card>}
    </div>
  );
}

function StoryPanel({ id, openCompany }: { id: string; openCompany: (s: string) => void }) {
  const st = useLoad<StoryDetail>(() => market.story(id), [id]);
  const [impact, setImpact] = useState<Impact | null>(null);
  const [busy, setBusy] = useState("");
  useEffect(() => setImpact(null), [id]);
  const s = st.data;
  if (!s) return <Card><Err text={st.err} />{!st.err && <Empty text="Loading…" />}</Card>;
  return (
    <div className="space-y-4">
      <Card title="Story">
        <div className="text-base font-medium text-white">{s.headline}</div>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400"><StatusChip s={s.status} />
          <span>{s.n_owners} independent publisher(s), {s.n_articles} article(s)</span><span>first seen {s.first_seen.slice(0, 16).replace("T", " ")}</span>
          <span>tone {s.sentiment >= 0 ? "+" : ""}{s.sentiment.toFixed(2)}</span></div>
        {s.conflicts.length > 0 && <div className="mt-2 text-xs text-red-200">⚠ {s.conflicts.join("; ")}</div>}
        {s.evidence?.notes?.map((n) => <div key={n} className="mt-1 text-[11px] text-slate-500">{n}</div>)}
        <div className="mt-2 flex flex-wrap gap-1">{s.entities.map((e) => (
          <button key={e.type + e.id} className="chip" onClick={() => (e.type === "company" ? openCompany(e.id) : undefined)}>{e.type}: {e.id}</button>))}</div>
        <div className="mt-3 flex gap-2">
          <button className="btn" disabled={!!busy} onClick={async () => { setBusy("Opening the original pages…"); try { st.setData(await market.verify(id)); } catch (e) { setBusy((e as Error).message); return; } setBusy(""); }}>Verify sources</button>
          <button className="btn" disabled={!!busy} onClick={async () => { setBusy("Analysing…"); try { setImpact(await market.impact(id)); } catch (e) { setBusy((e as Error).message); return; } setBusy(""); }}>Market impact</button>
          <span className="self-center text-[11px] text-slate-400">{busy}</span>
        </div>
      </Card>
      <Card title="Sources">
        <ul className="space-y-1.5 text-xs">{s.articles.map((ar) => {
          const insp = s.evidence?.inspected?.find((i) => i.url === ar.url);
          return <li key={ar.id} className={ar.syndicated_of ? "opacity-50" : ""}>
            <a className="text-aura-cyan hover:underline" href={ar.url} target="_blank" rel="noreferrer">{ar.title}</a>
            <div className="text-[10.5px] text-slate-500">{ar.source_name} · {ar.owner} · {ar.tier} · {ar.claim_type} · {ar.published_at?.slice(0, 16).replace("T", " ") ?? "time unknown"}
              {ar.syndicated_of && " · duplicate copy, not counted"}
              {insp && <span className={insp.access === "ok" ? "text-emerald-300" : "text-amber-300"}> · checked: {insp.detail}{insp.date_mismatch ? " (date differs from the feed)" : ""}</span>}</div>
          </li>;
        })}</ul>
        {s.evidence?.inspection_summary && <div className="mt-2 text-[11px] text-slate-400">{s.evidence.inspection_summary}</div>}
      </Card>
      {impact && <ImpactCard impact={impact} openCompany={openCompany} />}
    </div>
  );
}

function ImpactCard({ impact, openCompany }: { impact: Impact; openCompany: (s: string) => void }) {
  const col = (title: string, rows: Impact["beneficiaries"], cls: string) => (
    <div><div className={`mb-1 text-xs ${cls}`}>{title}</div>
      {!rows.length && <div className="text-[11px] text-slate-500">none identified</div>}
      {rows.slice(0, 8).map((r) => <button key={r.symbol} onClick={() => openCompany(r.symbol)} className="block w-full rounded p-1 text-left hover:bg-white/[0.04]" title={r.paths.map((p) => `${p.why} [${p.basis}]`).join("\n")}>
        <span className="text-[12px] text-slate-100">{r.symbol}</span> <span className="text-[10.5px] text-slate-500">{r.paths[0]?.why}</span></button>)}</div>);
  return (
    <Card title="Event to market (hypotheses, not facts)">
      <div className="mb-2 text-[11px] text-slate-400">Drivers: {impact.event_types.map((e) => `${e.driver.replace(/_/g, " ")} ${e.direction > 0 ? "up" : e.direction < 0 ? "down" : "(direction unclear)"}`).join(", ") || "none recognised"}</div>
      <div className="grid grid-cols-2 gap-3">{col("Potential beneficiaries", impact.beneficiaries, "text-emerald-300")}{col("Potentially hurt", impact.negatively_affected, "text-red-300")}</div>
      {impact.historical_comparables.reactions.length > 0 && <div className="mt-3 text-xs"><div className="text-slate-400">How similar past events played out (stored data)</div>
        {impact.historical_comparables.reactions.map((r) => <div key={r.symbol}>{r.symbol}: average {pct(r.mean_abnormal_5d)} vs benchmark over 5 days, positive {Math.round(r.share_positive * 100)}% of {r.n_events} events</div>)}</div>}
      <div className="mt-3 space-y-1 text-xs">{impact.scenarios.map((s) => <div key={s.name}><b className="text-slate-200">{s.name}:</b> <span className="text-slate-400">{s.description}</span></div>)}</div>
      <ul className="mt-3 list-disc space-y-0.5 pl-4 text-[11px] text-amber-200/90">{impact.uncertainties.map((u) => <li key={u}>{u}</li>)}</ul>
    </Card>
  );
}

function FollowsCard() {
  const f = useLoad<Follow[]>(() => market.follows(), []);
  const [kind, setKind] = useState("company");
  const [value, setValue] = useState("");
  return (
    <Card title="You follow">
      <div className="flex flex-wrap gap-1">{(f.data ?? []).map((x) => (
        <button key={x.id} className="chip" title="Unfollow" onClick={async () => { await market.unfollow(x.id); void f.load(); }}>{x.kind}: {x.value} ✕</button>))}</div>
      <div className="mt-2 flex gap-2">
        <select className="input w-28" value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Follow kind">
          {["company", "sector", "country", "person", "topic", "keyword", "event"].map((k) => <option key={k}>{k}</option>)}</select>
        <input className="input flex-1" placeholder="e.g. TCS, semiconductors, IN, RBI" value={value} onChange={(e) => setValue(e.target.value)} />
        <button className="btn" disabled={!value.trim()} onClick={async () => { await market.follow(kind, kind === "company" ? value.trim().toUpperCase() : value.trim()); setValue(""); void f.load(); }}>Follow</button>
      </div>
    </Card>
  );
}

function FeedsCard() {
  const f = useLoad<Feed[]>(() => market.feeds(), []);
  return (
    <Card title="News sources">
      <ul className="max-h-48 space-y-1 overflow-y-auto text-[11px]">{(f.data ?? []).map((x) => (
        <li key={x.id} className="flex items-center gap-2">
          <input type="checkbox" checked={!!x.enabled} aria-label={`Use ${x.name}`} onChange={async (e) => { await market.toggleFeed(x.id, e.target.checked); void f.load(); }} />
          <span className="flex-1 truncate text-slate-200" title={x.licence}>{x.name}</span><span className="text-slate-500">{x.tier}</span>
          <span className={x.last_status === "ok" ? "text-emerald-300" : x.last_status ? "text-amber-300" : "text-slate-600"} title={x.last_status ?? "not fetched yet"}>
            {x.last_status === "ok" ? `ok · ${x.last_count}` : x.last_status ? "failing" : "–"}</span>
        </li>))}</ul>
    </Card>
  );
}

/* ---------------- C. Market Command Centre ---------------- */
function MarketsView({ openCompany }: { openCompany: (s: string) => void }) {
  const inst = useLoad<Instrument[]>(() => market.instruments(), []);
  const info = useLoad(() => market.importInfo(), []);
  const ops = useLoad(() => market.opportunities(), []);
  const [sparks, setSparks] = useState<Record<string, Bar[]>>({});
  const [msg, setMsg] = useState("");
  useEffect(() => {
    const covered = (inst.data ?? []).filter((i) => i.coverage);
    void Promise.all(covered.map(async (i) => [i.symbol, (await market.bars(i.symbol)).slice(-60)] as const))
      .then((rows) => setSparks(Object.fromEntries(rows))).catch(() => undefined);
  }, [inst.data]);
  const rows = (inst.data ?? []).filter((i) => i.coverage).sort((a, b) => (a.kind === "index" ? -1 : 0) - (b.kind === "index" ? -1 : 0));
  const sectors = useMemo(() => {
    const m: Record<string, number[]> = {};
    for (const i of rows) { const b = sparks[i.symbol]; if (i.kind === "equity" && b?.length > 1) (m[i.sector] ??= []).push(b[b.length - 1].close / b[b.length - 2].close - 1); }
    return Object.entries(m).map(([s, v]) => ({ s, avg: v.reduce((x, y) => x + y, 0) / v.length, up: v.filter((x) => x > 0).length, n: v.length })).sort((a, b) => b.avg - a.avg);
  }, [rows, sparks]);
  const doImport = async () => {
    setMsg("Importing…");
    try { const r = await market.importFolder(); setMsg(`${r.imported} file(s) imported. ` + r.files.filter((f) => f.status === "skipped" || f.status === "failed").map((f) => `${f.file}: ${f.reason}`).join(" ")); }
    catch (e) { setMsg((e as Error).message); }
    void inst.load(); void info.load();
  };
  return (
    <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-4">
      <div className="space-y-4">
        <Card title="Watchlist (stored prices)">
          {!rows.length && <Empty text="No prices stored yet. Put NSE or BSE CSV downloads in the import folder and press Import." />}
          <table className="w-full text-xs"><tbody>{rows.map((i) => {
            const b = sparks[i.symbol] ?? []; const ch = b.length > 1 ? b[b.length - 1].close / b[b.length - 2].close - 1 : null;
            return <tr key={i.symbol} className="cursor-pointer border-b border-white/5 hover:bg-white/[0.03]" onClick={() => openCompany(i.symbol)}>
              <td className="py-1.5"><div className="text-slate-100">{i.symbol}</div><div className="text-[10px] text-slate-500">{i.name}</div></td>
              <td className="text-right text-slate-200">{b.length ? b[b.length - 1].close.toFixed(2) : ""}</td>
              <td className={`text-right ${ch == null ? "" : ch >= 0 ? "text-emerald-300" : "text-red-300"}`}>{pct(ch, 2)}</td>
              <td className="pl-3"><Spark values={b.map((x) => x.close)} up={(ch ?? 0) >= 0} /></td>
              <td className="text-right text-[10px] text-slate-500">to {i.coverage?.to}</td></tr>;
          })}</tbody></table>
        </Card>
        <Card title="Sector moves, latest day (stored members)">
          {!sectors.length && <Empty text="Needs stored prices for at least one company." />}
          {sectors.map((s) => <div key={s.s} className="flex items-center gap-2 text-xs"><span className="w-40 truncate text-slate-300">{s.s.replace(/_/g, " ")}</span>
            <div className="h-1.5 flex-1 rounded bg-white/5"><div className={`h-full rounded ${s.avg >= 0 ? "bg-emerald-400/70" : "bg-red-400/70"}`} style={{ width: `${Math.min(100, Math.abs(s.avg) * 2000)}%` }} /></div>
            <span className="w-16 text-right">{pct(s.avg, 2)}</span><span className="w-14 text-right text-slate-500">{s.up}/{s.n} up</span></div>)}
        </Card>
      </div>
      <div className="space-y-4">
        <Card title="Import prices (CSV)">
          <div className="text-[11px] text-slate-400">{info.data?.how}</div>
          <div className="mt-1 break-all font-mono text-[10.5px] text-slate-300">{info.data?.folder}</div>
          <div className="mt-1 text-[11px] text-slate-500">{info.data?.csv_files.length ?? 0} CSV file(s) in the folder</div>
          <button className="btn mt-2" onClick={() => void doImport()}>Import</button>
          {msg && <div className="mt-2 text-[11px] text-slate-300">{msg}</div>}
        </Card>
        <Card title="Opportunity leads">
          <div className="mb-1 text-[10.5px] text-slate-500">{ops.data?.note}</div>
          <Findings rows={ops.data?.findings ?? []} openCompany={openCompany} />
        </Card>
      </div>
    </div>
  );
}

function Findings({ rows, openCompany }: { rows: Finding[]; openCompany: (s: string) => void }) {
  if (!rows.length) return <Empty text="Nothing flagged in the stored data." />;
  return <ul className="max-h-[420px] space-y-1.5 overflow-y-auto pr-1">{rows.map((f, i) => (
    <li key={f.symbol + f.kind + i} className="rounded-lg border border-white/5 p-2">
      <div className="flex items-center gap-2 text-xs"><button className="text-aura-cyan hover:underline" onClick={() => openCompany(f.symbol)}>{f.symbol}</button>
        <span className="text-slate-300">{f.kind.replace(/_/g, " ")}</span><span className="ml-auto text-[10px] text-slate-500">evidence {f.evidence_quality} · score {f.score}</span></div>
      <div className="mt-0.5 text-[11px] text-slate-400">{f.evidence.join("; ")}</div>
      <div className="mt-0.5 text-[10.5px] text-amber-200/80">{f.uncertainty}</div></li>))}</ul>;
}

/* ---------------- D. Predictive Analytics Lab ---------------- */
function SymbolPicker({ symbol, setSymbol }: { symbol: string; setSymbol: (s: string) => void }) {
  const inst = useLoad<Instrument[]>(() => market.instruments(), []);
  return <select className="input w-56" value={symbol} onChange={(e) => setSymbol(e.target.value)} aria-label="Instrument">
    {(inst.data ?? []).map((i) => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}{i.coverage ? "" : " (no data)"}</option>)}</select>;
}

function PredictView({ symbol, setSymbol }: { symbol: string; setSymbol: (s: string) => void }) {
  const [h, setH] = useState("1m");
  const [bt, setBt] = useState<Backtest | null>(null);
  const [fc, setFc] = useState<Forecast | null>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const ledger = useLoad<Forecast[]>(() => market.ledger(), []);
  const score = useLoad<Scoreboard>(() => market.scoreboard(), []);
  useEffect(() => { setBt(null); setFc(null); void market.bars(symbol).then((b) => setBars(b.slice(-250))).catch(() => setBars([])); }, [symbol]);
  const run = async (what: "bt" | "fc") => {
    setErr(""); setBusy(what === "bt" ? "Running walk-forward backtest…" : "Forecasting…");
    try {
      if (what === "bt") { const r = await market.backtest(symbol, h); if (!r.available) setErr(r.reason ?? "not enough data"); else setBt(r); }
      else { const r = await market.forecast(symbol, h); if (r.available === false) setErr(r.reason ?? "not enough data"); else { setFc(r); void ledger.load(); } }
    } catch (e) { setErr((e as Error).message); }
    setBusy("");
  };
  const chosen = bt ? bt.test[bt.chosen_model] : null;
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <SymbolPicker symbol={symbol} setSymbol={setSymbol} />
          <div className="flex gap-1">{HORIZONS.map((x) => <button key={x} onClick={() => setH(x)} className={`chip ${x === h ? "border-aura-cyan/60 text-white" : ""}`}>{x}</button>)}</div>
          <button className="btn" disabled={!!busy} onClick={() => void run("bt")}>Backtest</button>
          <button className="btn" disabled={!!busy} onClick={() => void run("fc")}>Forecast and record</button>
          <span className="text-[11px] text-slate-400">{busy}</span>
        </div>
        <div className="mt-1 text-[10.5px] text-slate-500">Every forecast is written to a permanent ledger before the outcome is known. Intraday forecasts aren't offered: no reliable licensed intraday data.</div>
        <Err text={err} />
      </Card>
      <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-4">
        <Card title={fc ? `${symbol}: forecast range over ${h}` : `${symbol}: last 250 trading days`}>
          <PriceChart bars={bars} ranges={fc?.price_range ? { low: fc.price_range.low_5pct, mid: fc.price_range.median, high: fc.price_range.high_95pct } : undefined} />
          {fc && <div className="mt-3 space-y-2 text-xs">
            <div className={fc.skill_earned ? "text-emerald-200" : "text-amber-200"}>{fc.label}</div>
            <ProbBar p={fc.p_up} />
            <div className="grid grid-cols-3 gap-2 text-slate-300"><div>Expected {pct(fc.exp_return)}</div><div>90% range {pct(fc.q05)} to {pct(fc.q95)}</div><div>Volatility {pct(fc.vol)}</div></div>
            <div><b className="text-slate-200">Could push it up:</b> <span className="text-slate-400">{fc.what_could_drive_it_up?.join("; ")}</span></div>
            <div><b className="text-slate-200">Could push it down:</b> <span className="text-slate-400">{fc.what_could_drive_it_down?.join("; ")}</span></div>
            <div className="text-[10.5px] text-slate-500">Model {fc.model}, data to {fc.data_cutoff}, ledger id {fc.id}</div>
          </div>}
        </Card>
        <Card title="Validation (out of sample)">
          {!bt && <Empty text="Run a backtest to see how the models did on data they never saw." />}
          {bt && chosen && <div className="space-y-2 text-xs">
            <div className={bt.skill_earned ? "text-emerald-200" : "text-amber-200"}>{bt.verdict}</div>
            <table className="w-full text-[11px]"><thead><tr className="text-slate-500"><th className="text-left">model</th><th>Brier</th><th>hit rate</th><th>Sharpe</th><th>max DD</th></tr></thead>
              <tbody>{Object.entries(bt.test).map(([k, v]) => <tr key={k} className={k === bt.chosen_model ? "text-white" : "text-slate-400"}>
                <td>{k}{k === bt.chosen_model ? " ★" : ""}</td><td className="text-center">{v.brier}</td><td className="text-center">{pct(v.directional_accuracy, 0)}</td>
                <td className="text-center">{v.strategy.sharpe ?? "n/a"}</td><td className="text-center">{pct(v.strategy.max_drawdown, 0)}</td></tr>)}</tbody></table>
            <div className="text-[10.5px] text-slate-500">Test: {bt.test_n} predictions from {bt.oos_from}. Buy and hold returned {pct(chosen.strategy.buy_hold_return)}; the long/flat strategy {pct(chosen.strategy.total_return)} after costs.</div>
            <Reliability bins={chosen.calibration} />
            <div className="text-[10.5px] text-slate-500">Dots on the dashed line mean the probabilities were well calibrated. ECE {chosen.ece}.</div>
          </div>}
        </Card>
      </div>
      <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-4">
        <Card title="Forecast ledger">
          <div className="mb-2 flex gap-2"><button className="btn" onClick={async () => { await market.resolve(); void ledger.load(); void score.load(); }}>Check outcomes</button></div>
          {!ledger.data?.length && <Empty text="No forecasts recorded yet." />}
          <table className="w-full text-[11px]"><tbody>{(ledger.data ?? []).slice(0, 40).map((f) => (
            <tr key={f.id} className="border-b border-white/5"><td className="py-1 text-slate-200">{f.symbol}</td><td className="text-slate-500">{f.horizon}d from {f.data_cutoff}</td>
              <td>P(rise) {Math.round(f.p_up * 100)}%</td><td className="text-slate-400">{pct(f.q05)}…{pct(f.q95)}</td>
              <td className={f.actual_return == null ? "text-slate-500" : (f.up ? 1 : 0) === (f.p_up > 0.5 ? 1 : 0) ? "text-emerald-300" : "text-red-300"}>
                {f.actual_return == null ? "open" : `${pct(f.actual_return)}${f.in_range ? " · in range" : " · outside range"}`}</td>
              <td className="text-[10px] text-slate-500">{f.skill_earned ? "validated" : "unvalidated"}</td></tr>))}</tbody></table>
        </Card>
        <Card title="Track record">
          {score.data && <div className="space-y-2 text-xs">
            <div className="text-slate-300">{score.data.summary}</div>
            <div className={score.data.chain.ok ? "text-emerald-300" : "text-red-300"}>{score.data.chain.ok ? `Ledger intact (${score.data.chain.checked} entries checked)` : "Ledger integrity check FAILED"}</div>
            {score.data.calibration && <Reliability bins={score.data.calibration} />}
          </div>}
        </Card>
      </div>
    </div>
  );
}

/* ---------------- E. Company Intelligence ---------------- */
function CompanyView({ symbol, setSymbol }: { symbol: string; setSymbol: (s: string) => void }) {
  const rep = useLoad<CompanyReport>(() => market.company(symbol), [symbol]);
  const why = useLoad<Why>(() => market.why(symbol), [symbol]);
  const [bars, setBars] = useState<Bar[]>([]);
  useEffect(() => {
    const from = new Date(); from.setFullYear(from.getFullYear() - 5);
    void market.bars(symbol, from.toISOString().slice(0, 10)).then(setBars).catch(() => setBars([]));
  }, [symbol]);
  const stanceCls: Record<string, string> = { positive: "text-emerald-300", negative: "text-red-300", unknown: "text-slate-500", neutral: "text-slate-300" };
  return (
    <div className="space-y-4">
      <Card><div className="flex items-center gap-3"><SymbolPicker symbol={symbol} setSymbol={setSymbol} /><span className="text-sm text-white">{rep.data?.name}</span></div></Card>
      <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-4">
        <Card title="Five years of prices"><PriceChart bars={bars} /></Card>
        <Card title={`Why did ${symbol} move${why.data?.date ? ` on ${why.data.date}` : ""}?`}>
          {why.data && !why.data.available && <Empty text={why.data.reason ?? "Not available"} />}
          {why.data?.available && <div className="space-y-1.5 text-xs">
            <div className="text-white">{pct(why.data.change, 2)}{why.data.benchmark_change != null && <span className="text-slate-400"> vs benchmark {pct(why.data.benchmark_change, 2)}</span>}
              {why.data.volume_vs_60d_avg != null && <span className="text-slate-400">, volume {why.data.volume_vs_60d_avg}x normal</span>}</div>
            {why.data.explanations.filter((e) => e.factor !== "market").map((e, i) => <div key={i}>• <span className="text-slate-400">{e.factor}:</span>{" "}
              {e.url ? <a className="text-aura-cyan hover:underline" href={e.url} target="_blank" rel="noreferrer">{e.evidence}</a> : e.evidence}
              {e.verification && <span className="text-slate-500"> ({e.verification.replace(/_/g, " ")})</span>}</div>)}
            <div className="text-slate-300">{why.data.conclusion}</div>
          </div>}
        </Card>
      </div>
      <Card title="Analyst findings">
        <Err text={rep.err} />
        {rep.data && <div className="grid grid-cols-2 gap-3">{rep.data.findings.map((f) => (
          <div key={f.role} className="rounded-xl border border-white/5 p-3">
            <div className="flex justify-between text-[10px] uppercase tracking-wider text-aura-soft/70"><span>{f.role_name}</span><span className={stanceCls[f.stance]}>{f.stance} · {f.confidence}</span></div>
            <div className="mt-1 text-xs text-slate-200">{f.claim}</div>
            {f.evidence.length > 0 && <ul className="mt-1 list-disc pl-4 text-[10.5px] text-slate-500">{f.evidence.slice(0, 4).map((e) => <li key={e}>{e}</li>)}</ul>}
          </div>))}</div>}
        {rep.data && <div className="mt-3 rounded-xl border border-aura-cyan/20 bg-aura-cyan/5 p-3 text-xs">
          <div className="text-white">{rep.data.synthesis.claim}</div>
          {rep.data.synthesis.disagreements.map((d) => <div key={d} className="text-amber-200">Disagreement: {d}</div>)}
          {rep.data.synthesis.unknowns.map((u) => <div key={u} className="text-slate-500">Unknown: {u}</div>)}
        </div>}
      </Card>
    </div>
  );
}

/* ---------------- F. Research Workbench ---------------- */
const EXAMPLES = [
  "What happened in the world today that could affect the Indian stock market?",
  "Which companies could benefit from the latest AI developments in Indian stocks?",
  "Find stocks showing patterns similar to previous major market rallies",
  "Analyse the last five years of Infosys alongside relevant news",
  "What sectors could see growth over the next six months in Indian equities?",
  "Why did TCS rise today?",
  "Which companies have improving fundamentals but haven't yet seen corresponding price movement in stocks?",
];

function ResearchView() {
  const a = useAura();
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");
  const sectors = useLoad(() => market.sectors(), []);
  const missions = a.missions.filter((m) => (m.plan as { planner?: string } | undefined)?.planner === "market-intelligence");
  const start = async () => {
    setErr("");
    try { await a.startMission(q, "analyze", false); a.setScreen("missions"); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] gap-4">
      <div className="space-y-4">
        <Card title="Research mission">
          <div className="flex gap-2"><input className="input flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask a market question" />
            <button className="btn" disabled={q.trim().length < 5} onClick={() => void start()}>Start</button></div>
          <div className="mt-2 text-[10.5px] text-slate-500">AURA gathers sourced findings, writes an answer that may only use them, then audits every number and citation. The audited report, with its sources, is the mission's deliverable.</div>
          <div className="mt-2 flex flex-wrap gap-1">{EXAMPLES.map((e) => <button key={e} className="chip text-left" onClick={() => setQ(e)}>{e}</button>)}</div>
          <Err text={err} />
        </Card>
        <Card title="Your market missions">
          {!missions.length && <Empty text="None yet." />}
          <ul className="space-y-1 text-xs">{missions.slice(0, 15).map((m) => <li key={m.id}><button className="text-left hover:text-white" onClick={() => { a.setFocusMission(m.id); a.setScreen("missions"); }}>
            <span className="text-slate-200">{m.title}</span> <span className="text-slate-500">· {m.status}</span></button></li>)}</ul>
        </Card>
      </div>
      <Card title="Sector evidence (descriptive, not a forecast)">
        <div className="mb-2 text-[10.5px] text-amber-200/80">{sectors.data?.limits}</div>
        {!sectors.data?.sectors.length && <Empty text="Needs verified news or stored prices." />}
        <ul className="space-y-2 text-xs">{(sectors.data?.sectors ?? []).slice(0, 12).map((s: SectorRow) => (
          <li key={s.sector}><div className="flex justify-between"><span className="text-slate-200">{s.label}</span>
            <span className="text-slate-400">news {s.news_score >= 0 ? "+" : ""}{s.news_score.toFixed(2)}{s.momentum_6m_median != null && ` · 6m ${pct(s.momentum_6m_median, 0)}`}{s.breadth_above_200d != null && ` · ${Math.round(s.breadth_above_200d * 100)}% above 200d`}</span></div>
            {s.drivers.slice(0, 2).map((d) => <div key={d} className="text-[10.5px] text-slate-500">{d}</div>)}</li>))}</ul>
      </Card>
    </div>
  );
}

/* ---------------- G. Risk Observatory ---------------- */
function RiskView({ openCompany }: { openCompany: (s: string) => void }) {
  const risks = useLoad(() => market.risks(), []);
  const score = useLoad<Scoreboard>(() => market.scoreboard(), []);
  const stories = useLoad<Story[]>(() => market.stories({ since_hours: 72 }), []);
  const neg = (stories.data ?? []).filter((s) => s.sentiment <= -0.3 && s.relevance >= 0.5).slice(0, 10);
  return (
    <div className="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] gap-4">
      <Card title="Market risk flags (stored data)"><Err text={risks.err} /><Findings rows={risks.data?.findings ?? []} openCompany={openCompany} /></Card>
      <div className="space-y-4">
        <Card title="Negative developments, last 72 hours">
          {!neg.length && <Empty text="No strongly negative market-relevant stories." />}
          <ul className="space-y-1 text-xs">{neg.map((s) => <li key={s.id} className="text-slate-200">• {s.headline} <StatusChip s={s.status} /></li>)}</ul>
        </Card>
        <Card title="Model uncertainty">
          <div className="text-xs text-slate-300">{score.data?.summary}</div>
          {score.data?.range_coverage_90 != null && <div className="mt-1 text-xs text-slate-400">90% ranges held {Math.round(score.data.range_coverage_90 * 100)}% of the time (should be about 90%).</div>}
          <div className="mt-2 text-[10.5px] text-slate-500">Downside scenarios for a single stock appear with each forecast in the Predictive Analytics Lab (5% worst-case range).</div>
        </Card>
      </div>
    </div>
  );
}
