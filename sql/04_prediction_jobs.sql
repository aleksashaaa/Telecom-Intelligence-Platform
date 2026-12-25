CREATE TABLE IF NOT EXISTS ml.prediction_jobs (
    job_id UUID PRIMARY KEY,
    domain TEXT NOT NULL CHECK (domain IN ('customers', 'network')),
    target_id TEXT CHECK (target_id IS NULL OR length(target_id) BETWEEN 1 AND 120),
    force BOOLEAN NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'success', 'partial', 'failed')),
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    dispatch_after TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_prediction_jobs_dispatch
    ON ml.prediction_jobs (dispatch_after)
    WHERE status IN ('queued', 'running');
