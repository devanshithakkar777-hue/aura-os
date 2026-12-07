import { useEffect, useState } from "react";
import { api } from "../lib/api";

/** Folders AURA's file and terminal tools may use. Only you can change this list. */
export function FolderAccess() {
  const [data, setData] = useState<{ folders: string[]; documents_dir: string } | null>(null);
  const [path, setPath] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.folders().then(setData).catch(() => undefined); }, []);
  const save = async (folders: string[]) => {
    setError(null);
    try { setData(await api.setFolders(folders)); setPath(""); } catch (e) { setError((e as Error).message); }
  };
  if (!data) return <div className="text-xs text-slate-500">Unavailable</div>;
  return (
    <div className="space-y-1.5 text-xs">
      <div className="break-all text-slate-400">Always: {data.documents_dir} <span className="text-slate-600">(AURA documents)</span></div>
      {data.folders.map((f) => (
        <div key={f} className="flex items-center gap-2">
          <span className="flex-1 break-all text-slate-200">{f}</span>
          <button className="text-slate-500 hover:text-red-300" onClick={() => void save(data.folders.filter((x) => x !== f))}>Remove</button>
        </div>
      ))}
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (path.trim()) void save([...data.folders, path.trim()]); }}>
        <input className="input flex-1" value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\Users\you\Projects\BizIQ" />
        <button className="btn" disabled={!path.trim()}>Add</button>
      </form>
      {error && <div className="text-red-300">{error}</div>}
      <div className="text-[11px] text-slate-500">File and terminal tools only work inside these folders, and anything that changes files still asks you first. Whole drives and your home folder can't be added.</div>
    </div>
  );
}
