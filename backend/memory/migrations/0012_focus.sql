-- ADHD-friendly focus kit (Devanshi asked 2026-12-09): tiny steps for a task, and focus sessions.
CREATE TABLE IF NOT EXISTS task_steps (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    title TEXT NOT NULL,
    minutes INTEGER NOT NULL,          -- 2 to 15
    done INTEGER NOT NULL DEFAULT 0,
    done_at TEXT,
    source TEXT NOT NULL DEFAULT 'template',   -- model | template | you
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_steps_task ON task_steps (task_id, idx);
CREATE TABLE IF NOT EXISTS focus_sessions (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    step_id TEXT,
    title TEXT NOT NULL,
    minutes INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    ended_at TEXT,
    outcome TEXT                        -- done | more_time | smaller | stopped
);
