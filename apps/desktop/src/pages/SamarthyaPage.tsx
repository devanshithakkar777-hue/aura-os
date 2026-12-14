import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { api, samarthyaFile } from "../lib/api";

/** Samarthya: education, career and growth inside AURA. Seven destinations plus an editorial desk and privacy.
 *  Every fact shown comes from reviewed, published content; drafts are labelled as drafts; personal records stay
 *  on this machine and agents see them only after a grant. No scores, ranks or streaks anywhere on this screen. */

type Tab = "journey" | "learn" | "explore" | "practise" | "grow" | "live" | "connect" | "editorial" | "privacy";
const TABS: { id: Tab; label: string }[] = [
  { id: "journey", label: "My Journey" }, { id: "learn", label: "Learn" }, { id: "explore", label: "Explore" },
  { id: "practise", label: "Practise" }, { id: "grow", label: "Grow" }, { id: "live", label: "Live" },
  { id: "connect", label: "Connect" }, { id: "editorial", label: "Editorial desk" }, { id: "privacy", label: "Privacy" },
];

type Rec = { id: string; kind: string; data: Record<string, unknown>; updated_at: string };
type Field = { key: string; label: string; type?: "text" | "date" | "list" | "area" | "select" | "number" | "bool"; options?: string[]; required?: boolean };
type Feature = { id: string; destination: string; name: string; integration: string; samarthya_status: string; note: string };

const err = (e: unknown) => (e as Error).message || "Something went wrong";

function Notice({ children, tone = "info" }: { children: React.ReactNode; tone?: "info" | "warn" | "error" }) {
  const c = tone === "error" ? "border-red-400/30 bg-red-500/10 text-red-200"
    : tone === "warn" ? "border-amber-400/30 bg-amber-500/10 text-amber-100" : "border-aura-line/15 bg-white/[0.03] text-slate-300";
  return <div role={tone === "error" ? "alert" : "note"} className={`rounded-xl border p-2 text-xs ${c}`}>{children}</div>;
}

/** Honest status of a destination: what is ported, what is not built yet. Nothing here claims "complete". */
function Capabilities({ destination }: { destination: string }) {
  const [rows, setRows] = useState<Feature[]>([]);
  useEffect(() => {
    api.samarthya<{ features: Feature[] }>(`/capabilities?destination=${destination}`).then((r) => setRows(r.features)).catch(() => setRows([]));
  }, [destination]);
  if (!rows.length) return null;
  const label = (f: Feature) => f.integration === "partial" ? "Partly available" : "Not in AURA yet";
  return (
    <Card title="What works here today">
      <ul className="space-y-1 text-xs">
        {rows.map((f) => (
          <li key={f.id} className="flex items-start gap-2">
            <span className={`mt-0.5 shrink-0 rounded border px-1 text-[10px] ${f.integration === "partial" ? "border-cyan-400/40 text-cyan-200" : "border-slate-600/50 text-slate-500"}`}>{label(f)}</span>
            <span className="text-slate-300">{f.name}{f.note && <span className="text-slate-500"> · {f.note}</span>}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[10.5px] text-slate-500">Nothing is marked complete until it has been checked on Windows.</p>
    </Card>
  );
}

function FieldInput({ f, value, onChange }: { f: Field; value: unknown; onChange: (v: unknown) => void }) {
  const id = `f-${f.key}`;
  const common = { id, "aria-label": f.label, className: "input w-full" };
  let el: React.ReactNode;
  if (f.type === "area") el = <textarea {...common} rows={3} value={(value as string) ?? ""} onChange={(e) => onChange(e.target.value)} />;
  else if (f.type === "select") el = (
    <select {...common} value={(value as string) ?? f.options?.[0]} onChange={(e) => onChange(e.target.value)}>
      {f.options?.map((o) => <option key={o} value={o}>{o.replace(/_/g, " ")}</option>)}
    </select>);
  else if (f.type === "list") el = <input {...common} placeholder="comma separated" value={Array.isArray(value) ? value.join(", ") : ((value as string) ?? "")}
    onChange={(e) => onChange(e.target.value.split(",").map((x) => x.trim()).filter(Boolean))} />;
  else if (f.type === "bool") el = <input id={id} type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} />;
  else el = <input {...common} type={f.type === "date" ? "date" : f.type === "number" ? "number" : "text"} value={(value as string | number) ?? ""}
    onChange={(e) => onChange(f.type === "number" ? Number(e.target.value) : e.target.value)} />;
  return <label htmlFor={id} className="block text-[11px] text-slate-400">{f.label}{f.required && " *"}<div className="mt-0.5">{el}</div></label>;
}

/** A list of your own records of one kind, with add, edit and delete. */
function Records({ kind, title, fields, summary, extra }: {
  kind: string; title: string; fields: Field[]; summary: (d: Record<string, unknown>) => string;
  extra?: (r: Rec) => React.ReactNode;
}) {
  const [rows, setRows] = useState<Rec[]>([]);
  const [form, setForm] = useState<Record<string, unknown> | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const load = () => api.samarthya<{ records: Rec[] }>(`/me/${kind}`).then((r) => setRows(r.records)).catch((e) => setMsg(err(e)));
  useEffect(() => { void load(); }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    if (!form) return;
    setMsg("");
    try {
      if (editing) await api.samarthya(`/me/${kind}/${editing}`, "PATCH", { data: form });
      else await api.samarthya(`/me/${kind}`, "POST", { data: form });
      setForm(null); setEditing(null); void load();
    } catch (e) { setMsg(err(e)); }
  };
  return (
    <Card title={title}>
      {msg && <Notice tone="error">{msg}</Notice>}
      <ul className="mt-1 space-y-1.5">
        {rows.map((r) => (
          <li key={r.id} className="flex items-start gap-2 rounded-lg border border-aura-line/10 px-2 py-1.5 text-xs">
            <span className="flex-1 text-slate-200">{summary(r.data)}</span>
            {extra?.(r)}
            <button className="text-slate-500 hover:text-white" onClick={() => { setEditing(r.id); setForm(r.data); }}>Edit</button>
            <button className="text-slate-500 hover:text-red-300" onClick={async () => { await api.samarthya(`/me/${kind}/${r.id}`, "DELETE"); void load(); }}>Delete</button>
          </li>
        ))}
        {!rows.length && <li className="text-xs text-slate-500">Nothing saved yet.</li>}
      </ul>
      {form ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          {fields.map((f) => <div key={f.key} className={f.type === "area" ? "col-span-2" : ""}>
            <FieldInput f={f} value={form[f.key]} onChange={(v) => setForm({ ...form, [f.key]: v })} /></div>)}
          <div className="col-span-2 flex gap-2">
            <button className="btn" onClick={() => void save()}>Save</button>
            <button className="text-xs text-slate-400 hover:text-white" onClick={() => { setForm(null); setEditing(null); }}>Cancel</button>
          </div>
        </div>
      ) : (kind !== "profile" || !rows.length) && (
        <button className="btn mt-3" onClick={() => setForm({})}>Add</button>
      )}
    </Card>
  );
}

function Ask() {
  const [q, setQ] = useState("");
  const [out, setOut] = useState<{ answered: boolean; answer: string; citations: { title: string; last_verified?: string; stale?: boolean }[] } | null>(null);
  const [msg, setMsg] = useState("");
  const go = async () => {
    setMsg("");
    try { setOut(await api.samarthya("/ask", "POST", { question: q })); } catch (e) { setMsg(err(e)); }
  };
  return (
    <Card title="Ask (sourced answers only)">
      <div className="flex gap-2">
        <input className="input flex-1" aria-label="Your question" placeholder="e.g. What does a data analyst need?" value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && q.trim().length >= 3) void go(); }} />
        <button className="btn" disabled={q.trim().length < 3} onClick={() => void go()}>Ask</button>
      </div>
      {msg && <Notice tone="error">{msg}</Notice>}
      {out && (
        <div className="mt-2 text-xs">
          <p className="whitespace-pre-wrap text-slate-200">{out.answer}</p>
          {out.citations.map((s, i) => <div key={i} className="mt-1 text-slate-500">[{i + 1}] {s.title}{s.last_verified && ` · checked ${s.last_verified}`}{s.stale && " · may be out of date"}</div>)}
          {!out.answered && <p className="mt-1 text-slate-500">Unanswered questions go to the editorial desk so a person can add a sourced answer.</p>}
        </div>
      )}
    </Card>
  );
}

type FitRow = Record<string, unknown> & { role?: { title?: string }; title?: string };
function MyFit() {
  const [rows, setRows] = useState<FitRow[] | null>(null);
  const [msg, setMsg] = useState("");
  const go = async () => {
    setMsg("");
    try { setRows((await api.samarthya<{ results: FitRow[] }>("/me/fit", "POST")).results); } catch (e) { setMsg(err(e)); setRows(null); }
  };
  return (
    <Card title="Roles and my fit">
      <p className="text-xs text-slate-400">Four separate answers per role (degree, interests, readiness, hiring pages). Never one score, never a qualified/not-qualified verdict.</p>
      <button className="btn mt-2" onClick={() => void go()}>Check with my profile</button>
      {msg && <div className="mt-2"><Notice tone="warn">{msg}</Notice></div>}
      {rows && !rows.length && <p className="mt-2 text-xs text-slate-500">No reviewed roles are published yet, so there is nothing to compare. Drafts are never used.</p>}
      {rows?.map((r, i) => (
        <pre key={i} className="mt-2 max-h-48 overflow-auto rounded-lg bg-black/30 p-2 text-[10.5px] text-slate-300">{JSON.stringify(r, null, 2)}</pre>
      ))}
    </Card>
  );
}

const CALCS: { id: string; name: string; fields: [string, string, number][] }[] = [
  { id: "emi", name: "Loan EMI", fields: [["principal", "Loan amount", 500000], ["annual_rate_pct", "Interest % a year", 10], ["months", "Months", 60]] },
  { id: "growth", name: "Savings growth", fields: [["principal", "Start amount", 10000], ["annual_rate_pct", "Return % a year", 7], ["years", "Years", 5], ["monthly_addition", "Added each month", 1000]] },
  { id: "inflation", name: "Inflation", fields: [["amount", "Amount", 100000], ["inflation_pct", "Inflation % a year", 6], ["years", "Years", 10]] },
  { id: "budget", name: "Budget split", fields: [["monthly_income", "Monthly income", 40000], ["needs_pct", "Needs %", 50], ["wants_pct", "Wants %", 30]] },
  { id: "goal", name: "Savings goal", fields: [["target", "Goal", 200000], ["current", "Saved now", 20000], ["monthly", "Saved each month", 5000]] },
  { id: "ctc", name: "CTC breakdown", fields: [["annual_ctc", "Annual CTC", 600000], ["variable_pct", "Variable %", 10]] },
];

function Calculators() {
  const [calc, setCalc] = useState(CALCS[0]);
  const [vals, setVals] = useState<Record<string, number>>({});
  const [out, setOut] = useState<Record<string, unknown> | null>(null);
  const [msg, setMsg] = useState("");
  const run = async () => {
    setMsg("");
    const body = Object.fromEntries(calc.fields.map(([k, , d]) => [k, vals[k] ?? d]));
    try { setOut(await api.samarthya(`/calc/${calc.id}`, "POST", body)); } catch (e) { setMsg(err(e)); setOut(null); }
  };
  return (
    <Card title="Money calculators">
      <div className="flex flex-wrap gap-1">
        {CALCS.map((c) => <button key={c.id} aria-pressed={c.id === calc.id} onClick={() => { setCalc(c); setVals({}); setOut(null); }}
          className={`rounded-lg border px-2 py-0.5 text-[11px] ${c.id === calc.id ? "border-aura-violet/50 text-white" : "border-aura-line/10 text-slate-400"}`}>{c.name}</button>)}
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2">
        {calc.fields.map(([k, label, d]) => (
          <label key={k} className="text-[11px] text-slate-400">{label}
            <input className="input mt-0.5 w-full" type="number" value={vals[k] ?? d} onChange={(e) => setVals({ ...vals, [k]: Number(e.target.value) })} /></label>
        ))}
      </div>
      <button className="btn mt-2" onClick={() => void run()}>Calculate</button>
      {msg && <div className="mt-2"><Notice tone="error">{msg}</Notice></div>}
      {out && (
        <div className="mt-2 text-xs">
          <dl className="grid grid-cols-2 gap-x-3 gap-y-0.5">
            {Object.entries(out).filter(([k, v]) => k !== "disclaimer" && (typeof v === "number" || typeof v === "string")).map(([k, v]) => (
              <div key={k} className="contents"><dt className="text-slate-500">{k.replace(/_/g, " ")}</dt><dd className="text-slate-200">{String(v)}</dd></div>
            ))}
          </dl>
          <p className="mt-1 text-[10.5px] text-slate-500">{String(out.disclaimer)}</p>
        </div>
      )}
    </Card>
  );
}

function ScamCheck() {
  const [text, setText] = useState("");
  const [out, setOut] = useState<{ verdict: string; summary: string; flags: { title?: string; why?: string }[] } | null>(null);
  const [msg, setMsg] = useState("");
  return (
    <Card title="Job offer scam check">
      <textarea className="input w-full" rows={4} aria-label="Paste the offer or message" placeholder="Paste the offer, message or email (kept on this machine, not saved)"
        value={text} onChange={(e) => setText(e.target.value)} />
      <button className="btn mt-2" disabled={text.trim().length < 10} onClick={async () => {
        setMsg(""); try { setOut(await api.samarthya("/scam-check", "POST", { text })); } catch (e) { setMsg(err(e)); }
      }}>Check</button>
      {msg && <div className="mt-2"><Notice tone="error">{msg}</Notice></div>}
      {out && (
        <div className="mt-2 text-xs">
          <div className="text-slate-200">{out.summary}</div>
          <ul className="mt-1 list-disc pl-4 text-slate-400">{out.flags.map((f, i) => <li key={i}>{f.title}{f.why && ` · ${f.why}`}</li>)}</ul>
        </div>
      )}
    </Card>
  );
}

type JEntry = { id: string; entry_date: string; text: string; mood: string | null };
function Journal() {
  const [entries, setEntries] = useState<JEntry[]>([]);
  const [status, setStatus] = useState<{ writable: boolean; note: string | null; key_storage: string } | null>(null);
  const [support, setSupport] = useState("");
  const [text, setText] = useState("");
  const [mood, setMood] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => api.samarthya<{ entries: JEntry[]; status: typeof status; support: string }>("/me/journal")
    .then((r) => { setEntries(r.entries); setStatus(r.status); setSupport(r.support); }).catch((e) => setMsg(err(e)));
  useEffect(() => { void load(); }, []);
  return (
    <Card title="Private journal (sensitive)">
      <p className="text-[11px] text-slate-400">Encrypted on this machine. No agent reads it unless you grant this one scope by name. It never diagnoses.</p>
      {status && !status.writable && <div className="mt-2"><Notice tone="warn">{status.note}</Notice></div>}
      {msg && <div className="mt-2"><Notice tone="error">{msg}</Notice></div>}
      <textarea className="input mt-2 w-full" rows={3} aria-label="Journal entry" value={text} onChange={(e) => setText(e.target.value)} placeholder="How are things today?" />
      <div className="mt-1 flex items-center gap-2">
        <select className="input" aria-label="Mood (optional)" value={mood} onChange={(e) => setMood(e.target.value)}>
          <option value="">Mood (optional)</option>
          {["very_low", "low", "okay", "good", "very_good"].map((m) => <option key={m} value={m}>{m.replace("_", " ")}</option>)}
        </select>
        <button className="btn" disabled={!status?.writable || (!text.trim() && !mood)} onClick={async () => {
          setMsg(""); try { await api.samarthya("/me/journal", "POST", { text, mood: mood || null }); setText(""); setMood(""); void load(); } catch (e) { setMsg(err(e)); }
        }}>Save privately</button>
      </div>
      <ul className="mt-2 space-y-1 text-xs">
        {entries.map((e) => (
          <li key={e.id} className="rounded-lg border border-aura-line/10 px-2 py-1">
            <span className="text-slate-500">{e.entry_date}{e.mood && ` · ${e.mood.replace("_", " ")}`}</span>
            <button className="float-right text-slate-500 hover:text-red-300" onClick={async () => { await api.samarthya(`/me/journal/${e.id}`, "DELETE"); void load(); }}>Delete</button>
            <div className="whitespace-pre-wrap text-slate-200">{e.text}</div>
          </li>
        ))}
      </ul>
      {support && <p className="mt-2 text-[10.5px] text-slate-500">{support}</p>}
    </Card>
  );
}


function Journey() {
  const [sections, setSections] = useState<string[]>(["education", "experience", "project", "skill"]);
  useEffect(() => { api.samarthya<{ sections: string[] }>("/me").then((r) => setSections(r.sections)).catch(() => undefined); }, []);
  const ics = async (id: string) => {
    const blob = await samarthyaFile(`/me/applications/${id}/reminder.ics`);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `deadline-${id}.ics`; a.click(); URL.revokeObjectURL(a.href);
  };
  return (
    <div className="grid grid-cols-2 gap-4">
      <Records kind="profile" title="Profile (anonymous by default)" summary={(d) =>
        [d.education_level, d.qualification_slug, (d.interests as string[] | undefined)?.join(", ")].filter(Boolean).join(" · ") || "Profile saved"}
        fields={[{ key: "display_name", label: "Name (optional)" }, { key: "education_level", label: "Education level" },
          { key: "qualification_slug", label: "Qualification (catalogue slug)" }, { key: "institution", label: "Institution" },
          { key: "interests", label: "Interests", type: "list" }, { key: "skills", label: "Skills", type: "list" },
          { key: "goals", label: "Goals", type: "area" }]} />
      <Records kind="application" title="Applications" summary={(d) => `${d.title} · ${d.organisation} · ${String(d.status).replace("_", " ")}${d.deadline ? ` · due ${d.deadline}` : ""}`}
        extra={(r) => r.data.deadline ? <button className="text-cyan-300 hover:text-white" onClick={() => void ics(r.id)}>Reminder (.ics)</button> : null}
        fields={[{ key: "title", label: "Role or programme", required: true }, { key: "organisation", label: "Organisation", required: true },
          { key: "official_url", label: "Official page (https)" }, { key: "deadline", label: "Deadline", type: "date" },
          { key: "status", label: "Status", type: "select", options: ["planned", "applied", "interview", "offer", "closed", "withdrawn"] },
          { key: "notes", label: "Notes", type: "area" }]} />
      <Records kind="entry" title="Master profile entries" summary={(d) => `${String(d.section)} · ${d.title}${d.organisation ? ` · ${d.organisation}` : ""}`}
        fields={[{ key: "section", label: "Section", type: "select", options: sections, required: true }, { key: "title", label: "Title", required: true },
          { key: "organisation", label: "Organisation" }, { key: "start_date", label: "Start", type: "date" }, { key: "end_date", label: "End", type: "date" },
          { key: "current", label: "Current", type: "bool" }, { key: "bullets", label: "Bullets", type: "list" }, { key: "detail", label: "Detail", type: "area" }]} />
      <Records kind="resume" title="Resume versions" summary={(d) => `${d.name}${d.target_role ? ` → ${d.target_role}` : ""} · ${(d.entry_ids as string[] | undefined)?.length ?? 0} entries`}
        fields={[{ key: "name", label: "Name", required: true }, { key: "target_role", label: "Target role" },
          { key: "entry_ids", label: "Entry ids", type: "list" }, { key: "summary", label: "Summary", type: "area" }]} />
      <GapCheck />
    </div>
  );
}

function GapCheck() {
  const [jd, setJd] = useState("");
  const [out, setOut] = useState<Record<string, unknown> | null>(null);
  const [msg, setMsg] = useState("");
  return (
    <Card title="Resume gap check">
      <textarea className="input w-full" rows={4} aria-label="Job description" placeholder="Paste a job description" value={jd} onChange={(e) => setJd(e.target.value)} />
      <button className="btn mt-2" disabled={jd.trim().length < 20} onClick={async () => {
        setMsg(""); try { setOut(await api.samarthya("/me/resume/gaps", "POST", { job_description: jd })); } catch (e) { setMsg(err(e)); }
      }}>Compare with my entries</button>
      {msg && <div className="mt-2"><Notice tone="error">{msg}</Notice></div>}
      {out && <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-black/30 p-2 text-[10.5px] text-slate-300">{JSON.stringify(out, null, 2)}</pre>}
    </Card>
  );
}

type Content = { id: string; kind: string; title: string; status: string; label: string; problems?: string[] };
function Editorial() {
  const [name, setName] = useState("");
  const [items, setItems] = useState<Content[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("draft");
  const [q, setQ] = useState("");
  const [unanswered, setUnanswered] = useState<{ example: string; times_asked: number }[]>([]);
  const [msg, setMsg] = useState("");
  const load = () => {
    api.samarthya<{ items: Content[]; total: number }>(`/content?status=${status}&q=${encodeURIComponent(q)}&limit=50`)
      .then((r) => { setItems(r.items); setTotal(r.total); }).catch((e) => setMsg(err(e)));
    api.samarthya<{ questions: { example: string; times_asked: number }[] }>("/unanswered")
      .then((r) => setUnanswered(r.questions)).catch(() => undefined);
  };
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (id: string, action: string) => {
    setMsg("");
    try {
      if (action === "submit") await api.samarthya(`/content/${id}/submit`, "POST", { editor: { name, role: "editor" } });
      else await api.samarthya(`/content/${id}/${action}`, "POST", { reviewer: { name, role: "reviewer" }, reason: action === "reject" || action === "unpublish" ? "Needs changes" : "" });
      load();
    } catch (e) { setMsg(err(e)); }
  };
  return (
    <div className="space-y-4">
      <Notice>Drafts are not facts. Publishing needs a named editor and a different named reviewer; an AI can never review. Placeholder sources block publishing.</Notice>
      <Card title="Who is working">
        <input className="input w-64" aria-label="Your name" placeholder="Your name (editor or reviewer)" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn ml-2" disabled={!name.trim()} onClick={async () => {
          setMsg(""); try { await api.samarthya("/content/import", "POST", { editor: { name, role: "editor" } }); load(); } catch (e) { setMsg(err(e)); }
        }}>Import Samarthya drafts</button>
      </Card>
      {msg && <Notice tone="error">{msg}</Notice>}
      <Card title={`Content (${total})`}>
        <div className="flex gap-2">
          <select className="input" aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {["draft", "in_review", "published", "unpublished"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
          </select>
          <input className="input flex-1" aria-label="Search" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") load(); }} />
        </div>
        <ul className="mt-2 space-y-1 text-xs">
          {items.map((it) => (
            <li key={it.id} className="flex items-center gap-2 rounded-lg border border-aura-line/10 px-2 py-1">
              <span className="w-24 shrink-0 text-slate-500">{it.kind}</span>
              <span className="flex-1 text-slate-200">{it.title}</span>
              <span className="text-[10px] text-slate-500">{it.label}</span>
              {it.status === "draft" && <button className="text-cyan-300 disabled:opacity-40" disabled={!name.trim()} onClick={() => void act(it.id, "submit")}>Submit</button>}
              {it.status === "in_review" && <>
                <button className="text-emerald-300 disabled:opacity-40" disabled={!name.trim()} onClick={() => void act(it.id, "approve")}>Approve</button>
                <button className="text-red-300 disabled:opacity-40" disabled={!name.trim()} onClick={() => void act(it.id, "reject")}>Reject</button></>}
              {it.status === "published" && <>
                <button className="text-cyan-300 disabled:opacity-40" disabled={!name.trim()} onClick={() => void act(it.id, "verify")}>Re-verify</button>
                <button className="text-red-300 disabled:opacity-40" disabled={!name.trim()} onClick={() => void act(it.id, "unpublish")}>Unpublish</button></>}
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Questions people asked that have no sourced answer">
        {unanswered.length ? <ul className="list-disc pl-4 text-xs text-slate-300">{unanswered.map((u, i) => <li key={i}>{u.example} ({u.times_asked}×)</li>)}</ul>
          : <p className="text-xs text-slate-500">None yet.</p>}
      </Card>
    </div>
  );
}

type Scope = { scope: string; what: string; sensitive: boolean; shared_with_agents: string[] };
function Privacy() {
  const [scopes, setScopes] = useState<Scope[]>([]);
  const [log, setLog] = useState<{ agent_id: string; scope: string; allowed: number; at: string }[]>([]);
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => {
    api.samarthya<{ scopes: Scope[] }>("/privacy").then((r) => setScopes(r.scopes)).catch((e) => setMsg(err(e)));
    api.samarthya<{ log: typeof log }>("/me/access-log").then((r) => setLog(r.log)).catch(() => undefined);
  };
  useEffect(() => { load(); }, []);
  const exportAll = async () => {
    const data = await api.samarthya("/export");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    a.download = "samarthya-export.json"; a.click(); URL.revokeObjectURL(a.href);
  };
  return (
    <div className="grid grid-cols-2 gap-4">
      <Card title="Who can read what">
        <ul className="space-y-1 text-xs">
          {scopes.map((s) => (
            <li key={s.scope}><span className="text-slate-200">{s.what}</span>{s.sensitive && <span className="ml-1 text-amber-300">(sensitive)</span>}
              <div className="text-slate-500">{s.shared_with_agents.length ? `Shared with: ${s.shared_with_agents.join(", ")}` : "Not shared with any agent"}</div></li>
          ))}
        </ul>
        <p className="mt-2 text-[10.5px] text-slate-500">Grant or revoke in Settings › Privacy. Agents can never grant themselves anything.</p>
      </Card>
      <Card title="Agent reads (most recent)">
        {log.length ? <ul className="space-y-0.5 text-xs">{log.slice(0, 20).map((l, i) => (
          <li key={i} className={l.allowed ? "text-slate-300" : "text-amber-200"}>{l.at.slice(0, 16).replace("T", " ")} · {l.agent_id} · {l.scope} · {l.allowed ? "allowed" : "refused"}</li>
        ))}</ul> : <p className="text-xs text-slate-500">No agent has asked yet.</p>}
      </Card>
      <Card title="Export">
        <button className="btn" onClick={() => void exportAll()}>Download everything (JSON)</button>
      </Card>
      <Card title="Delete everything in Samarthya">
        {msg && <Notice tone="error">{msg}</Notice>}
        <input className="input w-full" aria-label="Type DELETE SAMARTHYA to confirm" placeholder="Type DELETE SAMARTHYA" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <button className="btn mt-2 border-red-400/40 text-red-200" disabled={confirm !== "DELETE SAMARTHYA"} onClick={async () => {
          setMsg(""); try { const r = await api.samarthya<{ note?: string }>("/delete", "POST", { confirm }); setMsg(r.note ?? "Deleted."); setConfirm(""); load(); } catch (e) { setMsg(err(e)); }
        }}>Delete permanently</button>
      </Card>
    </div>
  );
}

export function SamarthyaPage() {
  const [tab, setTab] = useState<Tab>("journey");
  const [ov, setOv] = useState<{ published_items: number } | null>(null);
  useEffect(() => { api.samarthya<{ published_items: number }>("").then(setOv).catch(() => setOv(null)); }, []);
  return (
    <Workspace title="Samarthya" subtitle={`Every potential deserves an opportunity · ${ov ? `${ov.published_items} reviewed items published` : "loading"} · private to this machine`}>
      <div role="tablist" aria-label="Samarthya destinations" className="mb-4 flex flex-wrap gap-1">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={`rounded-lg border px-2.5 py-1 text-xs ${tab === t.id ? "border-aura-violet/50 bg-aura-violet/10 text-white" : "border-aura-line/10 text-slate-400 hover:text-white"}`}>{t.label}</button>
        ))}
      </div>
      <div role="tabpanel" className="space-y-4">
        {tab === "journey" && <><Journey /><Capabilities destination="journey" /></>}
        {tab === "learn" && <div className="grid grid-cols-2 gap-4">
          <Ask />
          <Records kind="learning" title="My learning plan" summary={(d) => `${d.title} · ${String(d.status).replace("_", " ")}${d.target_date ? ` · by ${d.target_date}` : ""}`}
            fields={[{ key: "title", label: "What to learn", required: true }, { key: "status", label: "Status", type: "select", options: ["planned", "in_progress", "done", "dropped"] },
              { key: "target_date", label: "Target date", type: "date" }, { key: "notes", label: "Notes", type: "area" }]} />
          <div className="col-span-2"><Capabilities destination="learn" /></div></div>}
        {tab === "explore" && <div className="grid grid-cols-2 gap-4"><MyFit /><Ask /><div className="col-span-2"><Capabilities destination="explore" /></div></div>}
        {tab === "practise" && <div className="grid grid-cols-2 gap-4">
          <Records kind="practice" title="Practice log (no scores, no streaks)" summary={(d) => `${d.on} · ${d.activity}${d.minutes ? ` · ${d.minutes} min` : ""}`}
            fields={[{ key: "activity", label: "What you practised", required: true }, { key: "on", label: "Date", type: "date" },
              { key: "minutes", label: "Minutes", type: "number" }, { key: "reflection", label: "What went well, what to try next", type: "area" }]} />
          <Capabilities destination="practise" /></div>}
        {tab === "grow" && <div className="grid grid-cols-2 gap-4">
          <Records kind="growth" title="Private growth log" summary={(d) => `${d.on} · ${d.title}`}
            fields={[{ key: "title", label: "Title", required: true }, { key: "on", label: "Date", type: "date" }, { key: "kind", label: "Type (log, goal, OKR, leadership)" }, { key: "detail", label: "Detail", type: "area" }]} />
          <Records kind="venture" title="Ventures" summary={(d) => `${d.name} · ${d.stage}${d.next_step ? ` · next: ${d.next_step}` : ""}`}
            fields={[{ key: "name", label: "Name", required: true }, { key: "stage", label: "Stage" }, { key: "problem", label: "Problem", type: "area" }, { key: "next_step", label: "Next step" }]} />
          <div className="col-span-2"><Capabilities destination="grow" /></div></div>}
        {tab === "live" && <div className="grid grid-cols-2 gap-4"><Calculators /><ScamCheck /><Journal /><Capabilities destination="live" /></div>}
        {tab === "connect" && <>
          <Notice>Connect needs real mentors, alumni and institutions. Nothing here is simulated: until people join, this destination stays empty.</Notice>
          <Capabilities destination="connect" /></>}
        {tab === "editorial" && <Editorial />}
        {tab === "privacy" && <Privacy />}
      </div>
    </Workspace>
  );
}
