-- Integration Marketplace discovery catalogue (Devanshi approved importing public-apis, 2026-12-09).
-- A listing is never proof that an API is safe, free or commercially usable: every entry starts unverified.
CREATE TABLE IF NOT EXISTS api_catalogue (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,                 -- e.g. public-apis
    name TEXT NOT NULL,
    url TEXT NOT NULL,                    -- documentation link from the listing
    host TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    auth TEXT NOT NULL DEFAULT '',        -- as listed: '', apiKey, OAuth, X-Mashape-Key, User-Agent
    https INTEGER,                        -- as listed (1/0/NULL)
    cors TEXT NOT NULL DEFAULT '',        -- as listed: yes | no | unknown
    sponsored INTEGER NOT NULL DEFAULT 0, -- paid listings at the top of the source list
    health_status TEXT NOT NULL DEFAULT 'unchecked',   -- unchecked | up | down | blocked
    http_code INTEGER,
    health_checked_at TEXT,
    licence_status TEXT NOT NULL DEFAULT 'unchecked',  -- unchecked | needs_review | unknown | reviewed_ok | reviewed_restricted | reviewed_not_commercial | rejected
    terms_url TEXT,
    pricing_seen INTEGER NOT NULL DEFAULT 0,
    licence_note TEXT NOT NULL DEFAULT '',
    licence_reviewed_by TEXT,
    licence_reviewed_at TEXT,
    imported_at TEXT NOT NULL,
    UNIQUE (source, url)
);
CREATE INDEX IF NOT EXISTS idx_api_catalogue_cat ON api_catalogue (category);
