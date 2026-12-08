import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface Bk { path: string; name: string; bytes: number; encrypted: boolean; modified: string }
interface Conf { auto: boolean; keep: number; folder: string; last_auto: string | null }

/** Backups: automatic daily copies, password-encrypted backups, verify and restore. */
export function Backups() {
  const [conf, setConf] = useState<Conf | null>(null);
  const [list, setList] = useState<Bk[]>([]);
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState("");
  const [restore, setRestore] = useState<{ path: string; pw: string; typed: string } | null>(null);
  const load = () => api.backups().then((r) => { setConf(r.config); setList(r.backups); }).catch(() => undefined);
  useEffect(() => { void load(); }, []);
  const run = async (fn: () => Promise<string>) => { setMsg("Working…"); try { setMsg(await fn()); void load(); } catch (e) { setMsg((e as Error).message); } };

  return (
    <div className="space-y-2 text-xs">
      <label className="flex items-center gap-2 text-slate-300">
        <input type="checkbox" checked={conf?.auto ?? true} onChange={(e) => conf && void api.backupConfig({ auto: e.target.checked, keep: conf.keep, folder: conf.folder }).then(load)} />
        Automatic daily backup (keeps the last {conf?.keep ?? 7}){conf?.last_auto ? ` · last ${new Date(conf.last_auto).toLocaleString()}` : ""}
      </label>
      <div className="truncate text-slate-500" title={conf?.folder}>Folder: {conf?.folder}</div>
      <div className="flex gap-2">
        <input className="input flex-1" type="password" placeholder="Password (optional)" title="Encrypts a new backup, or opens an encrypted one" value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="btn" onClick={() => void run(async () => { const b = await api.createBackup(pw || null); setPw(""); return `Saved ${b.path.split(/[\\/]/).pop()}${b.encrypted ? " (encrypted)" : ""}`; })}>Back up now</button>
      </div>
      <div className="text-slate-500">Includes conversations, memories, tasks, missions and documents. Keys and passwords stay in Windows Credential Manager and are never in backups. Keep a copy off this PC, for example on OneDrive or a USB drive.</div>
      <div className="max-h-40 space-y-1 overflow-y-auto">
        {list.map((b) => (
          <div key={b.path} className="flex items-center gap-2 text-slate-300">
            <span className="flex-1 truncate" title={b.path}>{b.encrypted ? "🔒 " : ""}{b.name}</span>
            <span className="text-slate-500">{(b.bytes / 1e6).toFixed(1)} MB</span>
            <button className="hover:text-aura-ink" onClick={() => void run(async () => { const v = await api.verifyBackup(b.path, b.encrypted ? pw : null); return `OK: ${v.files} files from ${new Date(v.created_at).toLocaleString()}`; })}>Verify</button>
            <button className="hover:text-red-300" onClick={() => setRestore({ path: b.path, pw: "", typed: "" })}>Restore</button>
          </div>
        ))}
        {!list.length && <div className="text-slate-500">No backups yet.</div>}
      </div>
      {restore && (
        <div className="rounded-xl border border-red-400/30 bg-red-500/10 p-3">
          <div className="text-red-200">Restore replaces everything AURA has now with this backup. A safety backup of the current state is saved first.</div>
          {restore.path.endsWith(".aurabak") && <input className="input mt-2 w-full" type="password" placeholder="Backup password" value={restore.pw} onChange={(e) => setRestore({ ...restore, pw: e.target.value })} />}
          <input className="input mt-2 w-full" placeholder="Type RESTORE to confirm" value={restore.typed} onChange={(e) => setRestore({ ...restore, typed: e.target.value })} />
          <div className="mt-2 flex gap-2">
            <button className="btn btn--reject" disabled={restore.typed !== "RESTORE"} onClick={() => void run(async () => { const r = await api.restoreBackup(restore.path, restore.pw || null); setRestore(null); return `Restored from ${new Date(r.restored_from).toLocaleString()}. ${r.note}`; })}>Restore</button>
            <button className="btn" onClick={() => setRestore(null)}>Cancel</button>
          </div>
        </div>
      )}
      {msg && <div className="text-aura-soft">{msg}</div>}
    </div>
  );
}
