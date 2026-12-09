-- Shared foundations used by Research, Market Intelligence and Samarthya (Devanshi, 2026-12-09):
-- one Evidence & Source layer, one consent model, one eval history.

-- Evidence & Source layer --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ev_sources (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,                 -- research | market | samarthya | ...
    url TEXT NOT NULL,                   -- canonical URL (or https://doi.org/<doi>)
    domain TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '',
    owner_group TEXT NOT NULL DEFAULT '', -- outlets of one group count as ONE independent source
    kind TEXT NOT NULL DEFAULT 'other',  -- official | academic | established | industry | news | aggregator | third_party | other
    doi TEXT NOT NULL DEFAULT '',
    published_on TEXT,
    retrieved_on TEXT NOT NULL,
    access TEXT NOT NULL DEFAULT 'ok',   -- ok | abstract | metadata | paywalled | unreachable
    meta TEXT NOT NULL DEFAULT '{}',
    UNIQUE (scope, url)
);
CREATE TABLE IF NOT EXISTS ev_claims (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    claim TEXT NOT NULL,
    status TEXT NOT NULL,                -- see backend/evidence/models.py CLAIM_STATUSES
    checker TEXT NOT NULL,               -- e.g. research.audit, market.verify, a person's name
    checked_at TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS ev_claim_sources (
    claim_id TEXT NOT NULL REFERENCES ev_claims(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES ev_sources(id) ON DELETE CASCADE,
    PRIMARY KEY (claim_id, source_id)
);
-- reviewed content (Samarthya articles, curated research notes...): draft -> in_review -> published
CREATE TABLE IF NOT EXISTS ev_items (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'article',
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    source_id TEXT REFERENCES ev_sources(id),
    last_verified TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    created_by TEXT NOT NULL,
    reviewed_by TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ev_audit (
    id TEXT PRIMARY KEY,
    target_id TEXT NOT NULL,             -- item, claim or source id
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ev_claims_scope ON ev_claims(scope);
CREATE INDEX IF NOT EXISTS idx_ev_items_scope ON ev_items(scope, status);
CREATE INDEX IF NOT EXISTS idx_ev_audit_target ON ev_audit(target_id);

-- Consent: which agent may read which scope of your personal data -----------------------------------
CREATE TABLE IF NOT EXISTS consent_grants (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    scope TEXT NOT NULL,                 -- e.g. career.resume, wellness.journal, profile.basic
    granted_at TEXT NOT NULL,
    granted_by TEXT NOT NULL DEFAULT 'user',
    revoked_at TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_consent ON consent_grants(agent_id, scope);
CREATE TABLE IF NOT EXISTS consent_settings (
    key TEXT PRIMARY KEY,                -- aggregate_opt_in | ...
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Eval history (dashboard) ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS eval_results (
    id TEXT PRIMARY KEY,
    suite TEXT NOT NULL,                 -- answer_quality | research | missions | market_forecast | ...
    metric TEXT NOT NULL,                -- e.g. pass_rate, citation_precision, brier
    value REAL NOT NULL,
    n INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL DEFAULT '',      -- run label: before, after, model name...
    higher_is_better INTEGER NOT NULL DEFAULT 1,
    recorded_at TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_eval ON eval_results(suite, metric, recorded_at);
