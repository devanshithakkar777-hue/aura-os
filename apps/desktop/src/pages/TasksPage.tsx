import { Workspace } from "../components/Workspace";
import { TaskPanel } from "../dashboard/TaskPanel";

export function TasksPage() {
  return (
    <Workspace title="Tasks" subtitle="Tasks you add, or that AURA detects in conversation, plus the live execution monitor.">
      <TaskPanel embedded />
    </Workspace>
  );
}
