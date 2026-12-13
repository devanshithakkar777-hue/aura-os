import { useEffect, useState } from "react";
import { WatchCard } from "./WatchCard";
import { Card, Workspace } from "../components/Workspace";
import { connectorData, usePublish } from "../experience/scenes/realms/data";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Connector, Tool } from "../lib/types";

/** Connections you set up yourself, plus forms that turn a request into an approval card.
 *  Secrets go to Windows Credential Manager and are never shown again. */
export function Integrations() {
  const a = useAura();
  const [tools, setTools] = useState<Tool[]>([]);
  const [conns, setConns] = useState<Connector[]>([]);
  usePublish(connectorData, conns);
  const load = () => { api.connectors().then(setConns).catch(() => undefined); api.tools().then(setTools).catch(() => undefined); };
  useEffect(load, []);
  const gh = conns.find((c) => c.id === "github"), em = conns.find((c) => c.id === "email");
  const m = a.models, v = a.voiceStatus;
  const rows: { name: string; ok: boolean; detail: string }[] = [
    { name: "Ollama (local models)", ok: Boolean(m?.ollama.reachable), detail: m?.ollama.reachable ? `${m.ollama.models.length} models installed · using ${m.ollama.model}` : "Not running. Install from ollama.com, then pull a model (see Profile → hardware)." },
    { name: "Claude (optional cloud)", ok: Boolean(m?.anthropic.configured), detail: m?.anthropic.configured ? "Key stored in Windows Credential Manager" : "Add a key in Settings." },
    { name: "OpenAI (optional cloud)", ok: Boolean(m?.openai.configured), detail: m?.openai.configured ? "Key stored in Windows Credential Manager" : "Add a key in Settings." },
    { name: "Speech recognition (faster-whisper)", ok: Boolean(v?.stt.installed), detail: v?.stt.installed ? `Model ${v.stt.model}` : "Run scripts\\setup_voice.ps1" },
    { name: "Wake word (Hey AURA)", ok: Boolean(v?.wake.ready), detail: v?.wake.reason ?? "Ready" },
  ];
  return (
    <Workspace screen="integrations" title="Integrations" subtitle="Accounts you connect yourself. Reading is automatic once connected; sending or changing anything needs your approval every time.">
      <div className="grid grid-cols-2 gap-5 2xl:grid-cols-3">
        {gh && <GithubCard c={gh} onChange={load} />}
        {em && <EmailCard c={em} onChange={load} />}
        <Compose gh={gh} em={em} />
        <WatchCard />
        <Card title="Local services">
          <div className="space-y-2">
            {rows.map((r) => (
              <div key={r.name} className="flex items-start gap-2 text-sm">
                <span className={r.ok ? "text-emerald-300" : "text-slate-500"}>{r.ok ? "●" : "○"}</span>
                <div><div className="text-slate-200">{r.name}</div><div className="text-xs text-slate-500">{r.detail}</div></div>
              </div>
            ))}
          </div>
        </Card>
        <Card title="Tool catalogue">
          <div className="space-y-1">
            {tools.map((t) => (
              <div key={t.name} className="flex items-center justify-between gap-3 text-xs">
                <span className="font-mono text-slate-300">{t.name}</span>
                <span className="text-slate-500">{t.implemented ? "available" : "records decision only"} · {t.permission}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </Workspace>
  );
}

function Status({ c }: { c: Connector }) {
  return <span className={`text-[11px] ${c.connected ? "text-aura-ok" : "text-slate-500"}`}>{c.connected ? "● connected" : "○ not connected"}</span>;
}

function GithubCard({ c, onChange }: { c: Connector; onChange: () => void }) {
  const [repos, setRepos] = useState((c.settings.repos ?? []).join("\n"));
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState("");
  const save = async () => {
    setMsg("Checking…");
    try {
      await api.connectGithub(repos.split(/[\n,]/).map((r) => r.trim()).filter(Boolean), token || null);
      setToken(""); setMsg("Saved."); onChange();
    } catch (e) { setMsg((e as Error).message); }
  };
  return (
    <Card title="GitHub">
      <div className="mb-2 flex justify-between"><Status c={c} />{c.settings.login && <span className="text-[11px] text-slate-400">as {c.settings.login}</span>}</div>
      <p className="mb-2 text-[11px] text-slate-500">{c.note} Create a fine-grained token at github.com → Settings → Developer settings, with Issues: read and write on the repositories below.</p>
      <input className="input mb-2 w-full" type="password" autoComplete="off" placeholder={c.secret_stored ? "Token stored · paste to replace" : "Fine-grained token"} value={token} onChange={(e) => setToken(e.target.value)} />
      <textarea className="input h-20 w-full font-mono text-xs" placeholder={"Repositories AURA may touch, one per line\nowner/name"} value={repos} onChange={(e) => setRepos(e.target.value)} />
      <div className="mt-2 flex items-center gap-2">
        <button className="btn" onClick={() => void save()}>Save & test</button>
        {c.connected && <button className="btn btn--reject" onClick={async () => { await api.disconnect("github"); setMsg("Disconnected and token removed."); onChange(); }}>Disconnect</button>}
        <span className="text-xs text-slate-400">{msg}</span>
      </div>
    </Card>
  );
}

function EmailCard({ c, onChange }: { c: Connector; onChange: () => void }) {
  const s = c.settings;
  const [f, setF] = useState({ address: s.address ?? "", display_name: s.display_name ?? "", smtp_host: s.smtp_host ?? "smtp.gmail.com",
    smtp_port: s.smtp_port ?? 465, imap_host: s.imap_host ?? "imap.gmail.com", imap_port: s.imap_port ?? 993 });
  const [pw, setPw] = useState("");
  const [adv, setAdv] = useState(false);
  const [msg, setMsg] = useState("");
  const save = async () => {
    setMsg("Signing in to test…");
    try { await api.connectEmail({ ...f, app_password: pw || null }); setPw(""); setMsg("Connected."); onChange(); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <Card title="Email">
      <div className="mb-2"><Status c={c} /></div>
      <p className="mb-2 text-[11px] text-slate-500">{c.note} Gmail: turn on 2-Step Verification, then create an app password at myaccount.google.com/apppasswords.</p>
      <div className="space-y-2">
        <input className="input w-full" placeholder="Your email address" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />
        <input className="input w-full" placeholder="Name shown to recipients" value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} />
        <input className="input w-full" type="password" autoComplete="off" placeholder={c.secret_stored ? "App password stored · paste to replace" : "App password (16 letters)"} value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="text-[11px] text-aura-soft/70 hover:text-aura-ink" onClick={() => setAdv(!adv)}>{adv ? "▾" : "▸"} Not Gmail? Server settings</button>
        {adv && <div className="grid grid-cols-[1fr_80px] gap-2">
          <input className="input" value={f.smtp_host} onChange={(e) => setF({ ...f, smtp_host: e.target.value })} />
          <input className="input" type="number" value={f.smtp_port} onChange={(e) => setF({ ...f, smtp_port: Number(e.target.value) })} />
          <input className="input" value={f.imap_host} onChange={(e) => setF({ ...f, imap_host: e.target.value })} />
          <input className="input" type="number" value={f.imap_port} onChange={(e) => setF({ ...f, imap_port: Number(e.target.value) })} />
        </div>}
      </div>
      <div className="mt-2 flex items-center gap-2">
        <button className="btn" onClick={() => void save()}>Save & test</button>
        {c.connected && <button className="btn btn--reject" onClick={async () => { await api.disconnect("email"); setMsg("Disconnected and password removed."); onChange(); }}>Disconnect</button>}
        <span className="text-xs text-slate-400">{msg}</span>
      </div>
    </Card>
  );
}

type Kind = "email" | "issue" | "event";

/** Every form here creates an approval card with the exact content. Nothing is sent until you approve. */
function Compose({ gh, em }: { gh?: Connector; em?: Connector }) {
  const a = useAura();
  const [kind, setKind] = useState<Kind>("email");
  const [f, setF] = useState({ to: "", subject: "", body: "", repo: "", title: "", start: "", minutes: 60, location: "" });
  const [msg, setMsg] = useState("");
  const submit = async () => {
    setMsg("");
    try {
      const r = kind === "email"
        ? await api.requestTool("email.send", "communication", { to: f.to.split(/[,;\s]+/).filter(Boolean), subject: f.subject, body: f.body }, `Email to ${f.to}: ${f.subject}`)
        : kind === "issue"
          ? await api.requestTool("github.modify", "developer", { operation: "create_issue", repo: f.repo, title: f.title, body: f.body }, `New issue in ${f.repo}: ${f.title}`)
          : await api.requestTool("calendar.create_event", "executive", { title: f.title, start: f.start, duration_minutes: f.minutes, location: f.location, description: f.body }, `Calendar: ${f.title} at ${f.start.replace("T", " ")}`);
      if (r.status === "queued") { setMsg("Waiting for your approval (Security, or the card on the Command Centre)."); setF({ ...f, subject: "", body: "", title: "" }); void a.refresh(); }
      else setMsg(r.reason ?? r.status);
    } catch (e) { setMsg((e as Error).message); }
  };
  const tabs: { k: Kind; label: string; off?: boolean }[] = [
    { k: "email", label: "Email", off: !em?.connected }, { k: "issue", label: "GitHub issue", off: !gh?.connected }, { k: "event", label: "Calendar event" },
  ];
  const off = tabs.find((t) => t.k === kind)?.off;
  return (
    <Card title="Ask AURA to send or create">
      <div className="mb-3 flex gap-1">{tabs.map((t) => (
        <button key={t.k} onClick={() => { setKind(t.k); setMsg(""); }} className={`pill ${kind === t.k ? "pill--on" : ""}`}>{t.label}</button>
      ))}</div>
      {off ? <div className="text-xs text-slate-500">Connect this account first.</div> : (
        <div className="space-y-2">
          {kind === "email" && <>
            <input className="input w-full" placeholder="To (comma separated)" value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} />
            <input className="input w-full" placeholder="Subject" value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} />
          </>}
          {kind === "issue" && <>
            <select className="input w-full" value={f.repo} onChange={(e) => setF({ ...f, repo: e.target.value })}>
              <option value="">Repository…</option>{(gh?.settings.repos ?? []).map((r) => <option key={r}>{r}</option>)}
            </select>
            <input className="input w-full" placeholder="Issue title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          </>}
          {kind === "event" && <>
            <input className="input w-full" placeholder="Event title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
            <div className="flex gap-2">
              <input className="input flex-1" type="datetime-local" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} />
              <input className="input w-24" type="number" min={5} value={f.minutes} onChange={(e) => setF({ ...f, minutes: Number(e.target.value) })} title="minutes" />
            </div>
            <input className="input w-full" placeholder="Location (optional)" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} />
          </>}
          <textarea className="input h-28 w-full" placeholder={kind === "event" ? "Notes (optional)" : "Message"} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
          <button className="btn" onClick={() => void submit()}>Prepare for approval</button>
        </div>
      )}
      {msg && <div className="mt-2 text-xs text-aura-soft">{msg}</div>}
    </Card>
  );
}
