import { useState } from "react";
import { useAura } from "../lib/store";
import { useExperience } from "../experience/ExperienceProvider";

/** Bottom bar: one input for typing and speaking. Both go through the same orchestrator. */
export function CommandBar() {
  const a = useAura();
  const xp = useExperience();
  const v = a.voice;
  const [text, setText] = useState("");
  const vs = a.voiceStatus;
  const pttReady = Boolean(vs?.push_to_talk);
  const wakeReady = Boolean(vs?.wake_word);
  const wakeTitle = wakeReady ? "Hands-free: say “Hey AURA”" : (v.wakeNote ?? vs?.wake.reason ?? "Wake word unavailable");

  return (
    <div className="absolute inset-x-0 bottom-0 z-20 flex flex-col items-center gap-2 pb-5">
      <div className="flex h-5 items-center gap-2 text-xs">
        <span className={`state-dot state-dot--${xp.visual}`} aria-hidden />
        <span data-testid="core-state" data-state={xp.visual} className="uppercase tracking-[0.25em] text-aura-soft/80">{xp.look.label}</span>
        {a.notice && <span className="ml-2 max-w-xl truncate text-amber-200/90" title={a.notice}>{a.notice}</span>}
        {a.notice && <button className="text-slate-500 hover:text-white" onClick={() => a.setNotice(null)}>✕</button>}
      </div>
      <form className="glass command flex w-[min(820px,92vw)] items-center gap-2 rounded-2xl p-2"
        onSubmit={(e) => { e.preventDefault(); void a.sendText(text); setText(""); }}>
        <button type="button" onClick={v.toggleTalk} disabled={!pttReady || v.muted}
          title={pttReady ? "Push to talk (or hold Space)" : "Voice not installed: run scripts\\setup_voice.ps1"}
          className={`mic ${v.recording ? "mic--rec" : ""} ${!pttReady || v.muted ? "opacity-40" : ""}`}>
          <MicIcon />
        </button>
        <input id="aura-command-input" aria-label="Message AURA" value={text} onChange={(e) => setText(e.target.value)} className="flex-1 bg-transparent px-2 text-[15px] text-white outline-none placeholder:text-slate-500"
          placeholder={v.recording ? "Listening… release Space or click the mic to send" : "Ask AURA anything, or hold Space to speak"} />
        <button type="button" onClick={() => void v.setWake(!v.wakeOn)} disabled={!wakeReady || v.muted} title={wakeTitle}
          className={`pill ${v.wakeOn ? "pill--on" : ""} ${!wakeReady ? "opacity-40" : ""}`}>Hey AURA</button>
        <button type="button" onClick={v.toggleMute} title={v.muted ? "Unmute microphone" : "Mute microphone"}
          className={`pill ${v.muted ? "pill--danger" : ""}`}>{v.muted ? "Muted" : "Mute"}</button>
        {v.speaking && <button type="button" onClick={v.stopSpeaking} className="pill" title="Interrupt (Esc)">Stop</button>}
        <button type="button" onClick={() => a.setChatOpen(!a.chatOpen)} className="pill">Chat</button>
        <button data-sound="ui.confirm" className="btn px-4" disabled={!text.trim()} title="Send (Enter)">Send</button>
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
