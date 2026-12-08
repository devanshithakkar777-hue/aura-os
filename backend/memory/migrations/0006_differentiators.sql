-- Milestone 5: World Model, Skill Forge, Agent Studio, Workspaces, Dream Engine.
CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,              -- person | project | goal | organisation | place | skill | topic
    name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'user',   -- user | profile | model
    confirmed INTEGER NOT NULL DEFAULT 1,  -- model extractions start unconfirmed
    workspace_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_entities_type_name ON entities(type, name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS relations (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    target_id TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,              -- works_on | part_of | knows | supports | related_to ...
    source TEXT NOT NULL DEFAULT 'user',
    confirmed INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_relations_unique ON relations(source_id, target_id, kind);
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    objective_template TEXT NOT NULL,   -- e.g. "Research {topic} and summarise"
    parameters TEXT NOT NULL DEFAULT '[]',
    plan TEXT NOT NULL DEFAULT '{}',    -- MissionPlan reused without re-planning
    source_mission_id TEXT,
    runs INTEGER NOT NULL DEFAULT 0,
    successes INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS custom_agents (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL,                 -- AgentProfile JSON
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    context TEXT NOT NULL DEFAULT '',   -- injected into prompts while active
    folder TEXT,
    color TEXT NOT NULL DEFAULT '#8b5cf6',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
ALTER TABLE missions ADD COLUMN workspace_id TEXT;
ALTER TABLE missions ADD COLUMN skill_id TEXT;
ALTER TABLE tasks ADD COLUMN workspace_id TEXT;
ALTER TABLE conversations ADD COLUMN workspace_id TEXT;
CREATE TABLE IF NOT EXISTS suggestions (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,                 -- task | mission | skill | goal | cleanup
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '{}',  -- what accepting does
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | accepted | dismissed
    fingerprint TEXT NOT NULL,          -- avoid suggesting the same thing twice
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_suggestions_fp ON suggestions(fingerprint);
