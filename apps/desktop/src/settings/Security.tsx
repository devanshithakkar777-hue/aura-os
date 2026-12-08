import { useEffect, useState } from "react";
import { api, type UpdateCheck } from "../lib/api";

type Enc = Awaited<ReturnType<typeof api.encryption>>;

/** Encryption at rest (SQLCipher) and the update check. Both are real calls; nothing here installs anything. */
export function Security() {
  const [enc, setEnc] = useState<Enc | null>(null);
  const [typed, setTyped] = useState("");
  const [upd, setUpd] = useState<UpdateCheck | null>(null);
  const [msg, setMsg] = useState("");
  const load = () => {
    api.encryption().then(setEnc).catch(() => undefined);
    api.updates().then((r) => setUpd(r.last)).catch(() => undefined);
  };
  useEffect(load, []);
  const word = enc?.enabled ? "DECRYPT" : "ENCRYPT";
  const toggle = async () => {
    setMsg("Working… AURA pauses database writes for a moment.");
    try { await api.setEncryption(word); setTyped(""); setMsg(enc?.enabled ? "Database decrypted." : "Database encrypted. Make a password backup now."); load(); }
    catch (e) { setMsg((e as Error).message); }
  };
  const check = async () => {
    setMsg("Checking GitHub…");
    try { setUpd(await api.checkUpdates()); setMsg(""); } catch (e) { setMsg((e as Error).message); }
  };

  return (
    <div className="space-y-3 text-xs">
      <div className="space-y-1">
        <div className="text-slate-300">
          Database encryption: <b className={enc?.enabled ? "text-emerald-300" : "text-amber-300"}>{enc ? (enc.enabled ? "on" : "off") : "…"}</b>
          {enc && !enc.available && <span className="text-red-300"> · SQLCipher is not installed</span>}
          {enc?.enabled && enc.key_present === false && <span className="text-red-300"> · key missing from Credential Manager</span>}
        </div>
        <div className="text-slate-500">{enc?.note}</div>
        {enc?.available && (
          <div className="flex gap-2">
            <input className="input flex-1" placeholder={`Type ${word} to confirm`} value={typed} onChange={(e) => setTyped(e.target.value)} />
            <button className="btn" disabled={typed !== word} onClick={() => void toggle()}>{enc.enabled ? "Decrypt" : "Encrypt"}</button>
          </div>
        )}
      </div>
      <div className="space-y-1">
        <div className="flex items-center gap-2 text-slate-300">
          <span className="flex-1">Updates{upd ? ` · checked ${new Date(upd.checked_at).toLocaleString()}` : ""}</span>
          <button className="btn" onClick={() => void check()}>Check now</button>
        </div>
        {upd && (
          <div className="text-slate-400">
            {upd.error ? <span className="text-amber-300">{upd.error}</span>
              : upd.update_available ? <span className="text-emerald-300">A newer version is available ({upd.latest}). {upd.how_to_update}</span>
              : <span>You are up to date (v{upd.current_version}{upd.current_commit ? `, ${upd.current_commit.slice(0, 7)}` : ""}).</span>}
          </div>
        )}
        <div className="text-slate-500">AURA only tells you about updates. It never downloads or installs one by itself.</div>
      </div>
      {msg && <div className="text-aura-soft">{msg}</div>}
    </div>
  );
}
