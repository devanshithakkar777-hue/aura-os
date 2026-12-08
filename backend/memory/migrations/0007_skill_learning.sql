-- Milestone 9: learn a skill by watching you (acceptance test 3), skill versions.
CREATE TABLE IF NOT EXISTS skill_recordings (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,               -- recording | stopped | saved | discarded
    started_at TEXT NOT NULL,
    stopped_at TEXT,
    skill_id TEXT,
    first_run INTEGER NOT NULL DEFAULT 0,  -- tool_runs rowids observed: first_run < rowid <= last_run
    last_run INTEGER
);
ALTER TABLE skills ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE skills ADD COLUMN parent_id TEXT;
