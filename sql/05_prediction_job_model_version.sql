ALTER TABLE ml.prediction_jobs
    ADD COLUMN IF NOT EXISTS model_version_id VARCHAR(50)
    REFERENCES ml.model_versions(model_version_id);
