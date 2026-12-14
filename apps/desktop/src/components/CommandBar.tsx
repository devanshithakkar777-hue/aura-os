import { useRef, useState, type DragEvent } from "react";
import type { Attachment, PickedFile } from "../lib/api";
import { useAura } from "../lib/store";

const STATUS_STYLE: Record<Attachment["status"], string> = {
  ready: "border-emerald-400/40 text-emerald-200", unsupported: "border-amber-400/40 text-amber-200",
  error: "border-rose-400/50 text-rose-200", skipped: "border-slate-500/50 text-slate-400",
};

function picked(list: FileList | null): PickedFile[] {
  // a folder picked with webkitdirectory keeps its relative path, so AURA sees the folder structure
  return Array.from(list ?? []).map((f) => ({ file: f, path: (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name }));
}

/** Files and folders dropped from Explorer. Folders are walked with the File System entry API. */
async function dropped(e: DragEvent): Promise<PickedFile[]> {
  const items = Array.from(e.dataTransfer.items ?? []);
  const entries = items.map((i) => (i as DataTransferItem & { webkitGetAsEntry?: () => FileSystemEntry | null }).webkitGetAsEntry?.()).filter(Boolean) as FileSystemEntry[];
  if (!entries.length) return picked(e.dataTransfer.files);
  const out: PickedFile[] = [];
  const walk = async (entry: FileSystemEntry, prefix: string): Promise<void> => {
    if (out.length >= 500) return;  // same limit as the backend
    if (entry.isFile) {
      const file = await new Promise<File>((res, rej) => (entry as FileSystemFileEntry).file(res, rej));
      out.push({ file, path: prefix + file.name });
    } else if (entry.isDirectory) {
      const reader = (entry as FileSystemDirectoryEntry).createReader();
      for (;;) {
        const batch = await new Promise<FileSystemEntry[]>((res, rej) => reader.readEntries(res, rej));
        if (!batch.length) break;
        for (const child of batch) await walk(child, `${prefix}${entry.name}/`);
      }
    }
  };
  for (const en of entries) await walk(en, "");
  return out;
}

function size(n: number) {
  return n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1048576).toFixed(1)} MB`;
}

const STATE_LABEL = {
  idle: "Ready", listening: "Listening…", thinking: "Thinking…", executing: "Executing…", speaking: "Speaking…", error: "Attention",
} as const;

/** Bottom bar: one input for typing and speaking. Both go through the same orchestrator. */
export function CommandBar() {
  const a = useAura();
  const v = a.voice;
  const [text, setText] = useState("");
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);
  const ready = a.pending.filter((x) => x.status === "ready").length;
  const vs = a.voiceStatus;
  const pttReady = Boolean(vs?.push_to_talk);
  const wakeReady = Boolean(vs?.wake_word);
  const wakeTitle = wakeReady ? "Hands-free: say “Hey AURA”" : (v.wakeNote ?? vs?.wake.reason ?? "Wake word unavailable");

  return (
    <div className="absolute inset-x-0 bottom-0 z-20 flex flex-col items-center gap-2 pb-5">
      <div className="flex h-5 items-center gap-2 text-xs">
        <span className={`state-dot state-dot--${a.coreState}`} />
        <span className="uppercase tracking-[0.25em] text-aura-soft/80">{STATE_LABEL[a.coreState]}</span>
        {a.notice && <span className="ml-2 max-w-xl truncate text-amber-200/90" title={a.notice}>{a.notice}</span>}
        {a.notice && <button className="text-slate-500 hover:text-white" onClick={() => a.setNotice(null)}>✕</button>}
      </div>
      {(a.pending.length > 0 || a.uploading > 0) && (
        <div className="flex w-[min(820px,92vw)] flex-wrap items-center gap-1.5 text-[11px]">
          {a.pending.slice(0, 12).map((f) => (
            <span key={f.id} title={`${f.rel_path} · ${size(f.size)} · ${f.status}${f.detail ? `: ${f.detail}` : ""}`}
              className={`glass flex max-w-[220px] items-center gap-1 rounded-full border px-2 py-0.5 ${STATUS_STYLE[f.status]}`}>
              <span className="truncate">{f.rel_path}</span>
              <button type="button" className="text-slate-400 hover:text-white" onClick={() => void a.removeAttachment(f.id)} aria-label={`Remove ${f.name}`}>✕</button>
            </span>
          ))}
          {a.pending.length > 12 && <span className="text-slate-400">+{a.pending.length - 12} more</span>}
          {a.uploading > 0 && <span className="text-aura-soft">Reading {a.uploading} file(s) on this PC…</span>}
          {a.pending.length > 0 && <span className="text-slate-500">{ready} readable · processed locally</span>}
        </div>
      )}
      <form className={`glass command flex w-[min(820px,92vw)] items-center gap-2 rounded-2xl p-2 ${drag ? "ring-2 ring-aura-cyan/60" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); void dropped(e).then(a.attach); }}
        onSubmit={(e) => { e.preventDefault(); void a.sendText(text); setText(""); }}>
        <input ref={fileRef} type="file" multiple hidden onChange={(e) => { void a.attach(picked(e.target.files)); e.target.value = ""; }} />
        <input ref={folderRef} type="file" hidden {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
          onChange={(e) => { void a.attach(picked(e.target.files)); e.target.value = ""; }} />
        <button type="button" className="pill" title="Attach files (or drop files and folders here)" onClick={() => fileRef.current?.click()}>＋ File</button>
        <button type="button" className="pill" title="Attach a whole folder (node_modules, .git and secret files are skipped)" onClick={() => folderRef.current?.click()}>Folder</button>
        <button type="button" onClick={v.toggleTalk} disabled={!pttReady || v.muted}
          title={pttReady ? "Push to talk (or hold Space)" : "Voice not installed: run scripts\\setup_voice.ps1"}
          className={`mic ${v.recording ? "mic--rec" : ""} ${!pttReady || v.muted ? "opacity-40" : ""}`}>
          <MicIcon />
        </button>
        <input value={text} onChange={(e) => setText(e.target.value)} className="flex-1 bg-transparent px-2 text-[15px] text-white outline-none placeholder:text-slate-500"
          placeholder={v.recording ? "Listening… release Space or click the mic to send" : "Ask AURA anything, or hold Space to speak"} />
        <button type="button" onClick={() => void v.setWake(!v.wakeOn)} disabled={!wakeReady || v.muted} title={wakeTitle}
          className={`pill ${v.wakeOn ? "pill--on" : ""} ${!wakeReady ? "opacity-40" : ""}`}>Hey AURA</button>
        <button type="button" onClick={v.toggleMute} title={v.muted ? "Unmute microphone" : "Mute microphone"}
          className={`pill ${v.muted ? "pill--danger" : ""}`}>{v.muted ? "Muted" : "Mute"}</button>
        {v.speaking && <button type="button" onClick={v.stopSpeaking} className="pill" title="Interrupt (Esc)">Stop</button>}
        <button type="button" onClick={() => a.setChatOpen(!a.chatOpen)} className="pill">Chat</button>
        {a.streaming
          ? <button type="button" data-testid="stop-reply" className="btn btn--reject px-4" onClick={a.stopReply}>Stop</button>
          : <button className="btn px-4" disabled={(!text.trim() && !ready) || a.uploading > 0}>Send</button>}
      </form>
    </div>
  );
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="9" y="3" width="6" height="12" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}
