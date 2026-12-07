-- Milestone 4: approved local actions are executed; record the outcome on the approval.
ALTER TABLE approvals ADD COLUMN execution_status TEXT NOT NULL DEFAULT 'not_executed';
ALTER TABLE approvals ADD COLUMN result TEXT NOT NULL DEFAULT '{}';
ALTER TABLE approvals ADD COLUMN executed_at TEXT;
CREATE TABLE IF NOT EXISTS tool_runs (
    id TEXT PRIMARY KEY,
    tool TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    approval_id TEXT,
    mission_id TEXT,
    arguments TEXT NOT NULL DEFAULT '{}',
    ok INTEGER NOT NULL,
    output TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tool_runs_created ON tool_runs(created_at);
