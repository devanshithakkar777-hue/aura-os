import { AgentInspector } from "./agents/AgentInspector";
import { AgentPanel } from "./agents/AgentPanel";
import { ApprovalCards } from "./approvals/ApprovalCards";
import { CommandBar } from "./components/CommandBar";
import { AuraScene } from "./components/core/AuraScene";
import { TopBar } from "./components/TopBar";
import { TaskPanel } from "./dashboard/TaskPanel";
import { useAura } from "./lib/store";
import { ConversationPanel } from "./pages/ConversationPanel";
import { SettingsPanel } from "./settings/SettingsPanel";

export default function App() {
  const a = useAura();
  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#03040b] text-slate-100">
      <AuraScene />
      <div className="scanlines pointer-events-none absolute inset-0 z-[5]" />
      <TopBar />
      <AgentPanel />
      <TaskPanel />
      <AgentInspector />
      <ConversationPanel />
      <ApprovalCards />
      <CommandBar />
      <SettingsPanel />
      {!a.online && (
        <div className="absolute left-1/2 top-1/2 z-10 -translate-x-1/2 translate-y-36 text-center text-sm text-slate-400">
          Waiting for AURA Core on 127.0.0.1:8765…
        </div>
      )}
    </div>
  );
}
