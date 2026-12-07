-- Milestone 1: correlate activity rows with the API request that caused them.
ALTER TABLE activity ADD COLUMN request_id TEXT;
CREATE INDEX IF NOT EXISTS idx_activity_request ON activity(request_id);
