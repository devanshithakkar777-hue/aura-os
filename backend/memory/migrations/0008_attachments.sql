-- Phase 2: files and folders you attach in a conversation (processed locally).
CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    conversation_id TEXT,              -- NULL until the message it was attached to is sent
    upload_id TEXT NOT NULL,           -- files sent together (a folder) share one upload id
    name TEXT NOT NULL,                -- file name
    rel_path TEXT NOT NULL,            -- path inside an uploaded folder, else the name
    mime TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,                -- text | code | pdf | docx | xlsx | csv | image | audio | video | archive | other
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL,              -- ready | unsupported | error | skipped
    detail TEXT NOT NULL DEFAULT '',   -- what was extracted, or why not
    chars INTEGER NOT NULL DEFAULT 0,  -- length of extracted text
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attachments_conv ON attachments(conversation_id);
