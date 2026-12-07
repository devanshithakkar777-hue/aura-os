import { useEffect, useState } from "react";
import { Card, Workspace } from "../components/Workspace";
import { api } from "../lib/api";
import { useAura } from "../lib/store";
import type { Tool } from "../lib/types";

/** Honest connection status. Nothing here pretends to be connected. */
export function Integrations() {
  const a = useAura();
  const [tools, setTools] = useState<Tool[]>([]);
  useEffect(() => { api.tools().then(setTools).catch(() => undefined); }, []);
  const m = a.models, v = a.voiceStatus;
  const rows: { name: string; ok: boolean; detail: string }[] = [
    { name: "Ollama (local models)", ok: Boolean(m?.ollama.reachable), detail: m?.ollama.reachable ? `${m.ollama.models.length} models installed · using ${m.ollama.model}` : "Not running. Install from ollama.com, then pull a model (see Profile → hardware)." },
    { name: "Claude (optional cloud)", ok: Boolean(m?.anthropic.configured), detail: m?.anthropic.configured ? "Key stored in Windows Credential Manager" : "Add a key in Settings. Messages are sent to Anthropic only when it is the active model." },
    { name: "OpenAI (optional cloud)", ok: Boolean(m?.openai.configured), detail: m?.openai.configured ? "Key stored in Windows Credential Manager" : "Add a key in Settings." },
    { name: "Speech recognition (faster-whisper)", ok: Boolean(v?.stt.installed), detail: v?.stt.installed ? `Model ${v.stt.model}` : "Run scripts\\setup_voice.ps1" },
    { name: "Wake word (Hey AURA)", ok: Boolean(v?.wake.ready), detail: v?.wake.reason ?? "Ready" },
  ];
  return (
    <Workspace title="Integrations" subtitle="What AURA can reach today. Accounts like Gmail, Calendar and GitHub connect in Milestone 4.">
      <div className="grid grid-cols-2 gap-5">
        <Card title="Connections">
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
                <span className="text-slate-500">{t.implemented ? "available" : "not built yet"} · {t.permission}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </Workspace>
  );
}
