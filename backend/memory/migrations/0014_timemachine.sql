-- Time Machine: every file change a tool makes is recorded with a snapshot first, so it can be undone.
CREATE TABLE IF NOT EXISTS tm_changes (
    id TEXT PRIMARY KEY,
    mission_id TEXT,
    approval_id TEXT,
    tool TEXT NOT NULL,
    action TEXT NOT NULL,               -- created, modified or deleted
    path TEXT NOT NULL,
    snapshot TEXT,                      -- copy of the file before the change (none for created)
    hash_before TEXT,
    hash_after TEXT,
    undone_at TEXT,
    undo_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tm_mission ON tm_changes(mission_id, created_at);
