-- HireFlow PostgreSQL Domain & Audit Tables
-- Runs automatically on first PostgreSQL container boot via docker-entrypoint-initdb.d.
-- Note: LangGraph's AsyncPostgresSaver.setup() automatically creates
-- `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, and `checkpoint_migrations`.

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    raw_description TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS workflow_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    stage TEXT NOT NULL, -- 'started', 'hitl_paused', 'resumed', 'completed'
    approved_candidate_ids JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_thread_id ON workflow_audit_logs(thread_id);
