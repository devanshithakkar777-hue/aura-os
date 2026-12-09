-- Identity-free list of questions a domain could not answer (Samarthya's editors' to-do list).
-- No user id, conversation id or profile data: only the redacted text and counts.
CREATE TABLE IF NOT EXISTS ev_questions (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    normalized TEXT NOT NULL,          -- lowercase, punctuation and personal details removed
    example TEXT NOT NULL,             -- one redacted example wording
    times_asked INTEGER NOT NULL DEFAULT 1,
    first_asked TEXT NOT NULL,
    last_asked TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',   -- open | answered | dismissed
    resolved_by TEXT,
    item_id TEXT,                       -- the ev_items entry that now answers it
    UNIQUE (scope, normalized)
);
CREATE INDEX IF NOT EXISTS idx_ev_questions_open ON ev_questions (scope, status, times_asked DESC);
