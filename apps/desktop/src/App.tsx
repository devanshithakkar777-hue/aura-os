import { AgentInspector } from "./agents/AgentInspector";
import { ApprovalCards } from "./approvals/ApprovalCards";
import { CommandBar } from "./components/CommandBar";
import { AuraScene } from "./components/core/AuraScene";
import { TopBar } from "./components/TopBar";
import { CommandHome } from "./command/CommandHome";
import { MissionComposer } from "./command/MissionComposer";
import { AgentsPage } from "./pages/AgentsPage";
import { MissionControl } from "./pages/MissionControl";
import { TasksPage } from "./pages/TasksPage";
import { useAura } from "./lib/store";
import { API_BASE } from "./lib/api";
import { ConversationPanel } from "./pages/ConversationPanel";
import { SettingsPanel } from "./settings/SettingsPanel";
import { AnimatePresence } from "framer-motion";
import { NavRail } from "./components/NavRail";
import { Integrations } from "./pages/Integrations";
import { MemoryExplorer } from "./pages/MemoryExplorer";
import { Onboarding } from "./pages/Onboarding";
import { ProfilePage } from "./pages/ProfilePage";
import { SecurityCentre } from "./pages/SecurityCentre";
import { SystemMonitor } from "./pages/SystemMonitor";
import { EvolutionPage } from "./pages/EvolutionPage";
import { SimulationLab } from "./pages/SimulationLab";
import { SkillForge } from "./pages/SkillForge";
import { WorkspacesPage } from "./pages/WorkspacesPage";
import { WorldModelPage } from "./pages/WorldModelPage";
import { SamarthyaPage } from "./pages/SamarthyaPage";

export default function App() {
  const a = useAura();
  return (
    <div className="relative h-screen w-screen overflow-hidden text-slate-100">
      <AuraScene />
      <div className="scanlines pointer-events-none absolute inset-0 z-[5]" />
      <TopBar />
      <NavRail />
      {a.screen === "command" && <>
        <CommandHome />
        <AgentInspector />
        <ApprovalCards />
      </>}
      <AnimatePresence mode="wait">
        {a.screen === "missions" && <MissionControl key="missions" />}
        {a.screen === "agents" && <AgentsPage key="agents" />}
        {a.screen === "tasks" && <TasksPage key="tasks" />}
        {a.screen === "memory" && <MemoryExplorer key="memory" />}
        {a.screen === "security" && <SecurityCentre key="security" />}
        {a.screen === "system" && <SystemMonitor key="system" />}
        {a.screen === "integrations" && <Integrations key="integrations" />}
        {a.screen === "profile" && <ProfilePage key="profile" />}
        {a.screen === "workspaces" && <WorkspacesPage key="workspaces" />}
        {a.screen === "skills" && <SkillForge key="skills" />}
        {a.screen === "world" && <WorldModelPage key="world" />}
        {a.screen === "simulation" && <SimulationLab key="simulation" />}
        {a.screen === "evolution" && <EvolutionPage key="evolution" />}
        {a.screen === "samarthya" && <SamarthyaPage key="samarthya" />}
      </AnimatePresence>
      <ConversationPanel />
      <CommandBar />
      <SettingsPanel />
      <MissionComposer />
      {a.online && a.onboarded === false && <Onboarding />}
      {!a.online && (
        <div className="absolute left-1/2 top-1/2 z-10 -translate-x-1/2 translate-y-36 text-center text-sm text-slate-400">
          Waiting for AURA Core on {API_BASE.replace(/^https?:\/\//, "")}…
        </div>
      )}
    </div>
  );
}
