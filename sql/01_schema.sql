-- 01_schema.sql
-- Consolidated schema for the Telecom Intelligence Platform.
--
-- Layers
--   staging   : import audit only (no raw source rows are stored)
--   core      : normalised operational entities (ERD_BSS + approved changes)
--   analytics : per-customer dashboard slice and churn feature table
--   ml        : MLflow metadata mirror, current predictions, history, runs

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS ml;
CREATE SCHEMA IF NOT EXISTS network;


-- --------------------------------------------------------------------------
-- staging
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS staging.import_batches (
    batch_id      TEXT PRIMARY KEY,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    status        TEXT NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'success', 'failed')),
    mode          TEXT NOT NULL DEFAULT 'full'
                  CHECK (mode IN ('full', 'incremental', 'dry-run')),
    source_files  JSONB NOT NULL DEFAULT '{}'::jsonb,
    row_counts    JSONB NOT NULL DEFAULT '{}'::jsonb,
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS staging.etl_issues (
    issue_id      BIGSERIAL PRIMARY KEY,
    batch_id      TEXT NOT NULL REFERENCES staging.import_batches(batch_id) ON DELETE CASCADE,
    issue_type    TEXT NOT NULL,
    customer_id   TEXT,
    field_name    TEXT,
    source_value  TEXT,
    other_value   TEXT,
    details       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Issues are read by batch and by issue type on the data-quality page.
CREATE INDEX IF NOT EXISTS ix_etl_issues_batch
    ON staging.etl_issues (batch_id);
CREATE INDEX IF NOT EXISTS ix_etl_issues_type
    ON staging.etl_issues (issue_type);


-- --------------------------------------------------------------------------
-- core: reference dictionaries
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.contract_types (
    contract_type_id  SMALLINT PRIMARY KEY,
    name              VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS core.payment_methods (
    payment_method_id SMALLINT PRIMARY KEY,
    name              VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS core.locations (
    zip_code   VARCHAR(20) PRIMARY KEY,
    country    VARCHAR(100) NOT NULL,
    state      VARCHAR(100) NOT NULL,
    city       VARCHAR(100) NOT NULL,
    latitude   NUMERIC(10, 6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude  NUMERIC(10, 6) NOT NULL CHECK (longitude BETWEEN -180 AND 180)
);


-- --------------------------------------------------------------------------
-- core: customer profile
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.customers (
    customer_id            VARCHAR(20) PRIMARY KEY,
    gender                 VARCHAR(20) NOT NULL CHECK (gender IN ('Male', 'Female')),
    senior_citizen         BOOLEAN NOT NULL,
    partner                BOOLEAN NOT NULL,
    dependents             BOOLEAN NOT NULL,
    zip_code               VARCHAR(20) NOT NULL REFERENCES core.locations(zip_code),
    tenure_months          INTEGER NOT NULL CHECK (tenure_months >= 0),
    contract_type_id       SMALLINT NOT NULL REFERENCES core.contract_types(contract_type_id),
    paperless_billing      BOOLEAN NOT NULL,
    payment_method_id      SMALLINT NOT NULL REFERENCES core.payment_methods(payment_method_id),
    referrals              INTEGER NOT NULL DEFAULT 0 CHECK (referrals >= 0),
    internet_service_type  VARCHAR(20) NOT NULL
                           CHECK (internet_service_type IN ('DSL', 'Cable', 'Fiber optic', 'None')),
    unlimited_data         BOOLEAN NOT NULL DEFAULT FALSE,
    created_when           TIMESTAMPTZ NOT NULL DEFAULT now(),
    modified_when          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- FK indexes only
CREATE INDEX IF NOT EXISTS ix_customers_zip_code
    ON core.customers (zip_code);
CREATE INDEX IF NOT EXISTS ix_customers_contract_type
    ON core.customers (contract_type_id);
CREATE INDEX IF NOT EXISTS ix_customers_payment_method
    ON core.customers (payment_method_id);


-- -- --------------------------------------------------------------------------
-- core: products and active services
-- -------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.product_catalog (
    product_id  VARCHAR(32) PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    type        VARCHAR(100) NOT NULL,
    category    VARCHAR(100) NOT NULL,
    price       NUMERIC(10, 2),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS core.service_instances (
    service_instance_id  VARCHAR(32) PRIMARY KEY,
    customer_id          VARCHAR(20) NOT NULL
                         REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    product_id           VARCHAR(32) NOT NULL
                         REFERENCES core.product_catalog(product_id),
    monthly_price        NUMERIC(10, 2),
    started_at           TIMESTAMPTZ,
    ended_at             TIMESTAMPTZ,
    -- The source is a current snapshot, so a customer has at most one active
    -- instance of each product. This is a correctness constraint, not an extra
    -- performance index.
    CONSTRAINT uq_service_instances_customer_product UNIQUE (customer_id, product_id),
    CONSTRAINT ck_service_instances_period
        CHECK (ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at)
);

-- customer_id lookups are served by the UNIQUE (customer_id, product_id)
-- index; only the product_id FK needs its own index.
CREATE INDEX IF NOT EXISTS ix_service_instances_product
    ON core.service_instances (product_id);


-- --------------------------------------------------------------------------
-- core: billing and customer status
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.customer_billing (
    customer_id              VARCHAR(20) PRIMARY KEY
                             REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    monthly_charge           NUMERIC(10, 2) NOT NULL CHECK (monthly_charge >= 0),
    -- monthly_charge minus the snapshot price of active service instances.
    monthly_adjustments      NUMERIC(10, 2),
    total_charges            NUMERIC(12, 2) CHECK (total_charges IS NULL OR total_charges >= 0),
    total_refunds            NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (total_refunds >= 0),
    total_extra_data_charges NUMERIC(10, 2) NOT NULL DEFAULT 0
                             CHECK (total_extra_data_charges >= 0),
    total_long_dist_charges  NUMERIC(10, 2) NOT NULL DEFAULT 0
                             CHECK (total_long_dist_charges >= 0),
    total_revenue            NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_revenue >= 0),
    avg_mothly_long_dist     NUMERIC(10, 2) NOT NULL DEFAULT 0
                             CHECK (avg_mothly_long_dist >= 0),
    "avg_monthly_GB"         NUMERIC(10, 2) NOT NULL DEFAULT 0
                             CHECK ("avg_monthly_GB" >= 0),
    modified_when            DATE
);

CREATE TABLE IF NOT EXISTS core.status (
    customer_id        VARCHAR(20) PRIMARY KEY
                       REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    status             VARCHAR(20) NOT NULL
                       CHECK (status IN ('Churned', 'Stayed', 'Joined')),
    satisfaction_score SMALLINT CHECK (satisfaction_score BETWEEN 1 AND 5),
    churn_category     VARCHAR(100),
    churn_reason       VARCHAR(200),
    cltv               NUMERIC(10, 2) CHECK (cltv IS NULL OR cltv >= 0),
    modified_when      DATE,
    -- Churn category/reason exist exactly for churned customers.
    CONSTRAINT ck_status_churn_details
        CHECK (
            (status = 'Churned' AND churn_category IS NOT NULL AND churn_reason IS NOT NULL)
            OR
            (status <> 'Churned' AND churn_category IS NULL AND churn_reason IS NULL)
        )
);

-- Used by dashboards that filter by customer status.
CREATE INDEX IF NOT EXISTS ix_status_status
    ON core.status (status);


-- --------------------------------------------------------------------------
-- core: transactional outbox for incremental ETL
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS core.data_change_log (
    change_id     BIGSERIAL PRIMARY KEY,
    customer_id   VARCHAR(20) NOT NULL,
    change_type   VARCHAR(10) NOT NULL
                  CHECK (change_type IN ('INSERT', 'UPDATE', 'DELETE')),
    status        VARCHAR(12) NOT NULL DEFAULT 'Pending'
                  CHECK (status IN ('Pending', 'Processing', 'Processed', 'Failed')),
    changed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at  TIMESTAMPTZ,
    etl_batch_id  TEXT,
    notes         TEXT
);

-- Polling query: pending changes ordered by time.
CREATE INDEX IF NOT EXISTS ix_data_change_log_status_changed
    ON core.data_change_log (status, changed_at);
-- Customer history / troubleshooting.
CREATE INDEX IF NOT EXISTS ix_data_change_log_customer
    ON core.data_change_log (customer_id);


-- --------------------------------------------------------------------------
-- analytics: dashboard slice
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS analytics.customer_analytics (
    customer_id                VARCHAR(20) PRIMARY KEY
                               REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    -- geography
    country                    VARCHAR(100),
    state                      VARCHAR(100),
    city                       VARCHAR(100),
    zip_code                   VARCHAR(20),
    latitude                   NUMERIC(10, 6),
    longitude                  NUMERIC(10, 6),
    -- demographics
    gender                     VARCHAR(20),
    senior_citizen             BOOLEAN,
    partner                    BOOLEAN,
    dependents                 BOOLEAN,
    -- customer / contract
    tenure_months              INTEGER,
    contract_type              VARCHAR(50),
    paperless_billing          BOOLEAN,
    payment_method             VARCHAR(50),
    internet_service_type      VARCHAR(20),
    unlimited_data             BOOLEAN,
    referrals                  INTEGER,
    -- services
    service_count              INTEGER,
    has_phone_service          BOOLEAN,
    has_multiple_lines         BOOLEAN,
    has_internet               BOOLEAN,
    has_online_security        BOOLEAN,
    has_online_backup          BOOLEAN,
    has_device_protection      BOOLEAN,
    has_tech_support           BOOLEAN,
    has_streaming_tv           BOOLEAN,
    has_streaming_movies       BOOLEAN,
    has_streaming_music        BOOLEAN,
    -- billing
    monthly_charge             NUMERIC(10, 2),
    monthly_adjustments        NUMERIC(10, 2),
    total_charges              NUMERIC(12, 2),
    total_refunds              NUMERIC(10, 2),
    total_extra_data_charges   NUMERIC(10, 2),
    total_long_dist_charges    NUMERIC(10, 2),
    total_revenue              NUMERIC(12, 2),
    avg_mothly_long_dist       NUMERIC(10, 2),
    "avg_monthly_GB"           NUMERIC(10, 2),
    -- status 
    status                     VARCHAR(20),
    satisfaction_score         SMALLINT,
    churn_category             VARCHAR(100),
    churn_reason               VARCHAR(200),
    cltv                       NUMERIC(10, 2),
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT now()
);


CREATE INDEX IF NOT EXISTS ix_customer_analytics_status
    ON analytics.customer_analytics (status);
CREATE INDEX IF NOT EXISTS ix_customer_analytics_contract
    ON analytics.customer_analytics (contract_type);


-- --------------------------------------------------------------------------
-- analytics: churn feature table (model input)
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS analytics.customer_churn_features (
    customer_id               VARCHAR(20) PRIMARY KEY
                              REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    gender                    VARCHAR(20),
    senior_citizen            BOOLEAN,
    partner                   BOOLEAN,
    dependents                BOOLEAN,
    tenure_months             INTEGER,
    contract_type             VARCHAR(50),
    paperless_billing         BOOLEAN,
    payment_method            VARCHAR(50),
    internet_service_type     VARCHAR(20),
    unlimited_data            BOOLEAN,
    monthly_charge            NUMERIC(10, 2),
    total_charges             NUMERIC(12, 2),
    total_refunds             NUMERIC(10, 2),
    total_extra_data_charges  NUMERIC(10, 2),
    total_long_dist_charges   NUMERIC(10, 2),
    total_revenue             NUMERIC(12, 2),
    avg_mothly_long_dist      NUMERIC(10, 2),
    "avg_monthly_GB"          NUMERIC(10, 2),
    referrals                 INTEGER,
    has_phone_service         BOOLEAN,
    has_multiple_lines        BOOLEAN,
    has_internet              BOOLEAN,
    has_online_security       BOOLEAN,
    has_online_backup         BOOLEAN,
    has_device_protection     BOOLEAN,
    has_tech_support          BOOLEAN,
    has_streaming_tv          BOOLEAN,
    has_streaming_movies      BOOLEAN,
    has_streaming_music       BOOLEAN,
    -- NULL means the outcome is not observed yet (unlabeled active customer).
    -- 1 = Churned, 0 = Stayed/Joined.
    target_churn              SMALLINT CHECK (target_churn IN (0, 1)),
    feature_schema_version    VARCHAR(20) NOT NULL,
    feature_hash              CHAR(64) NOT NULL,
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Upgrade path for databases created when target_churn was NOT NULL.
ALTER TABLE analytics.customer_churn_features
    ALTER COLUMN target_churn DROP NOT NULL;

CREATE INDEX IF NOT EXISTS ix_customer_churn_features_target
    ON analytics.customer_churn_features (target_churn);


-- --------------------------------------------------------------------------
-- ml: MLflow registry mirror
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ml.models (
    model_id           VARCHAR(50) PRIMARY KEY,
    name               VARCHAR(100) NOT NULL UNIQUE,
    model_type         VARCHAR(50) NOT NULL,
    mlflow_model_name  VARCHAR(100) NOT NULL,
    created_when       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ml.model_versions (
    model_version_id  VARCHAR(50) PRIMARY KEY,
    model_id          VARCHAR(50) NOT NULL REFERENCES ml.models(model_id) ON DELETE CASCADE,
    mlflow_version    VARCHAR(50),
    mlflow_run_id     VARCHAR(100),
    feature_version   VARCHAR(50) NOT NULL,
    preprocessing_version VARCHAR(50),
    feature_list      JSONB NOT NULL DEFAULT '[]'::jsonb,
    alias             VARCHAR(20) CHECK (alias IS NULL OR alias IN ('candidate', 'champion')),
    is_active         BOOLEAN NOT NULL DEFAULT FALSE,
    activated_when    TIMESTAMPTZ,
    created_when      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (model_id, mlflow_version)
);

-- Upgrade path for databases created before preprocessing_version was added.
ALTER TABLE ml.model_versions
    ADD COLUMN IF NOT EXISTS preprocessing_version VARCHAR(50);

ALTER TABLE ml.model_versions
    ALTER COLUMN mlflow_version DROP NOT NULL;

COMMENT ON COLUMN ml.model_versions.mlflow_version IS
    'MLflow Registry version number; NULL when the artifact was not registered.';
COMMENT ON COLUMN ml.model_versions.is_active IS
    'Serving flag; TRUE only for the PostgreSQL champion alias.';

-- At most one champion per model. Enforced in PostgreSQL, not only in MLflow.
CREATE UNIQUE INDEX IF NOT EXISTS uq_model_versions_one_champion
    ON ml.model_versions (model_id)
    WHERE alias = 'champion';

-- At most one candidate per model mirrors MLflow alias semantics.
CREATE UNIQUE INDEX IF NOT EXISTS uq_model_versions_one_candidate
    ON ml.model_versions (model_id)
    WHERE alias = 'candidate';


-- --------------------------------------------------------------------------
-- ml: current predictions, history, batch runs
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ml.churn_predictions (
    customer_id             VARCHAR(20) PRIMARY KEY
                            REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    model_version_id        VARCHAR(50) NOT NULL
                            REFERENCES ml.model_versions(model_version_id),
    feature_hash            CHAR(64) NOT NULL,
    churn_probability       NUMERIC(6, 5) NOT NULL
                            CHECK (churn_probability BETWEEN 0 AND 1),
    risk_level              VARCHAR(10) NOT NULL
                            CHECK (risk_level IN ('Low', 'Medium', 'High')),
    trigger_reason          VARCHAR(30) NOT NULL
                            CHECK (trigger_reason IN
                                   ('initial', 'data_changed', 'new_model_version', 'manual')),
    feature_schema_version  VARCHAR(20) NOT NULL,
    preprocessing_version   VARCHAR(50),
    predicted_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_churn_predictions_model
    ON ml.churn_predictions (model_version_id);
CREATE INDEX IF NOT EXISTS ix_churn_predictions_predicted_at
    ON ml.churn_predictions (predicted_at DESC);

CREATE TABLE IF NOT EXISTS ml.churn_prediction_history (
    prediction_id           BIGSERIAL PRIMARY KEY,
    customer_id             VARCHAR(20) NOT NULL
                            REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    model_version_id        VARCHAR(50) NOT NULL
                            REFERENCES ml.model_versions(model_version_id),
    feature_hash            CHAR(64) NOT NULL,
    churn_probability       NUMERIC(6, 5) NOT NULL
                            CHECK (churn_probability BETWEEN 0 AND 1),
    risk_level              VARCHAR(10) NOT NULL
                            CHECK (risk_level IN ('Low', 'Medium', 'High')),
    trigger_reason          VARCHAR(30) NOT NULL
                            CHECK (trigger_reason IN
                                   ('initial', 'data_changed', 'new_model_version', 'manual')),
    feature_schema_version  VARCHAR(20) NOT NULL,
    preprocessing_version   VARCHAR(50),
    predicted_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- One history row per (customer, model, feature hash). Re-running with the
    -- same inputs reuses the existing prediction and does not duplicate it.
    CONSTRAINT uq_prediction_history_input UNIQUE
        (customer_id, model_version_id, feature_hash)
);

CREATE INDEX IF NOT EXISTS ix_prediction_history_customer_time
    ON ml.churn_prediction_history (customer_id, predicted_at DESC);

CREATE TABLE IF NOT EXISTS ml.prediction_runs (
    run_id             UUID PRIMARY KEY,
    model_version_id   VARCHAR(50) NOT NULL
                       REFERENCES ml.model_versions(model_version_id),
    started_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at        TIMESTAMPTZ,
    status             VARCHAR(10) NOT NULL DEFAULT 'running'
                       CHECK (status IN ('running', 'success', 'partial', 'failed')),
    total_customers    INTEGER NOT NULL DEFAULT 0,
    processed          INTEGER NOT NULL DEFAULT 0,
    skipped            INTEGER NOT NULL DEFAULT 0,
    failed             INTEGER NOT NULL DEFAULT 0,
    triggered_by       VARCHAR(100),
    notes              TEXT
);

CREATE INDEX IF NOT EXISTS ix_prediction_runs_model
    ON ml.prediction_runs (model_version_id);
CREATE INDEX IF NOT EXISTS ix_prediction_runs_started
    ON ml.prediction_runs (started_at DESC);

CREATE TABLE IF NOT EXISTS ml.prediction_run_items (
    run_id          UUID NOT NULL REFERENCES ml.prediction_runs(run_id) ON DELETE CASCADE,
    customer_id     VARCHAR(20) NOT NULL,
    status          VARCHAR(10) NOT NULL
                    CHECK (status IN ('success', 'skipped', 'failed')),
    trigger_reason  VARCHAR(30),
    error_message   TEXT,
    processed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, customer_id)
);

-- Retry of failed items inside a run.
CREATE INDEX IF NOT EXISTS ix_prediction_run_items_status
    ON ml.prediction_run_items (run_id, status);


-- --------------------------------------------------------------------------
-- network: TelecomTS metadata and prediction layer
-- --------------------------------------------------------------------------
--
-- Features (187), labels, and splits live in parquet files
-- (data/network/telecomts_chunks.parquet, data/network/splits/*.parquet).
-- PostgreSQL stores dataset provenance, windows metadata, and predictions.
-- The shared model registry is ml.models / ml.model_versions.

CREATE TABLE IF NOT EXISTS network.datasets (
    dataset_id       VARCHAR(100) PRIMARY KEY,
    name             VARCHAR(200) NOT NULL,
    dataset_version  VARCHAR(100) NOT NULL,
    source_url       TEXT,
    metadata         JSONB NOT NULL DEFAULT '{}'::jsonb,
    imported_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS network.source_files (
    file_path       VARCHAR(255) PRIMARY KEY,
    dataset_id      VARCHAR(100) NOT NULL
                    REFERENCES network.datasets(dataset_id) ON DELETE CASCADE,
    scenario        VARCHAR(150),
    sha256          CHAR(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    n_windows       INTEGER NOT NULL CHECK (n_windows >= 0),
    split           VARCHAR(12) NOT NULL
                    CHECK (split IN ('train', 'validation', 'test')),
    split_seed      INTEGER NOT NULL,
    imported_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_network_source_files_dataset
    ON network.source_files (dataset_id);
CREATE INDEX IF NOT EXISTS ix_network_source_files_split
    ON network.source_files (split);

CREATE TABLE IF NOT EXISTS network.fragments (
    fragment_id       VARCHAR(120) PRIMARY KEY,
    dataset_id        VARCHAR(100) NOT NULL
                      REFERENCES network.datasets(dataset_id) ON DELETE CASCADE,
    file_path         VARCHAR(255) NOT NULL
                      REFERENCES network.source_files(file_path) ON DELETE CASCADE,
    chunk_index       INTEGER NOT NULL CHECK (chunk_index >= 0),
    start_time        TIMESTAMPTZ NOT NULL,
    end_time          TIMESTAMPTZ NOT NULL,
    sampling_rate_hz  SMALLINT NOT NULL CHECK (sampling_rate_hz > 0),
    num_timesteps     SMALLINT NOT NULL CHECK (num_timesteps > 0),
    application       VARCHAR(100),
    zone              VARCHAR(100),
    mobility          VARCHAR(100),
    congestion        VARCHAR(100),
    created_when      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_network_fragments_file_chunk UNIQUE (file_path, chunk_index),
    CONSTRAINT ck_network_fragments_period CHECK (end_time >= start_time)
);

-- The UNIQUE (file_path, chunk_index) index already serves file_path lookups.
CREATE INDEX IF NOT EXISTS ix_network_fragments_start_time
    ON network.fragments (start_time);
CREATE INDEX IF NOT EXISTS ix_network_fragments_dataset
    ON network.fragments (dataset_id);

CREATE TABLE IF NOT EXISTS network.prediction_runs (
    run_id           UUID PRIMARY KEY,
    model_version_id VARCHAR(50) NOT NULL
                     REFERENCES ml.model_versions(model_version_id),
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    status           VARCHAR(10) NOT NULL DEFAULT 'running'
                     CHECK (status IN ('running', 'success', 'partial', 'failed')),
    total_fragments  INTEGER NOT NULL DEFAULT 0 CHECK (total_fragments >= 0),
    processed        INTEGER NOT NULL DEFAULT 0 CHECK (processed >= 0),
    skipped          INTEGER NOT NULL DEFAULT 0 CHECK (skipped >= 0),
    failed           INTEGER NOT NULL DEFAULT 0 CHECK (failed >= 0),
    triggered_by     VARCHAR(100),
    notes            TEXT
);

CREATE INDEX IF NOT EXISTS ix_network_prediction_runs_model
    ON network.prediction_runs (model_version_id);
CREATE INDEX IF NOT EXISTS ix_network_prediction_runs_started
    ON network.prediction_runs (started_at DESC);

CREATE TABLE IF NOT EXISTS network.fragment_predictions (
    fragment_id             VARCHAR(120) PRIMARY KEY
                            REFERENCES network.fragments(fragment_id) ON DELETE CASCADE,
    model_version_id        VARCHAR(50) NOT NULL
                            REFERENCES ml.model_versions(model_version_id),
    anomaly_score           NUMERIC(6, 5) NOT NULL
                            CHECK (anomaly_score BETWEEN 0 AND 1),
    is_anomaly              BOOLEAN NOT NULL,
    threshold               NUMERIC(6, 5) NOT NULL
                            CHECK (threshold BETWEEN 0 AND 1),
    trigger_reason          VARCHAR(30) NOT NULL
                            CHECK (trigger_reason IN
                                   ('initial', 'feature_schema_changed',
                                    'new_model_version', 'manual')),
    feature_schema_version  VARCHAR(20) NOT NULL,
    preprocessing_version   VARCHAR(50),
    predicted_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_network_fragment_predictions_model
    ON network.fragment_predictions (model_version_id);
CREATE INDEX IF NOT EXISTS ix_network_fragment_predictions_predicted_at
    ON network.fragment_predictions (predicted_at DESC);

CREATE TABLE IF NOT EXISTS network.fragment_prediction_history (
    prediction_id           BIGSERIAL PRIMARY KEY,
    run_id                  UUID NOT NULL
                            REFERENCES network.prediction_runs(run_id) ON DELETE CASCADE,
    fragment_id             VARCHAR(120) NOT NULL
                            REFERENCES network.fragments(fragment_id) ON DELETE CASCADE,
    model_version_id        VARCHAR(50) NOT NULL
                            REFERENCES ml.model_versions(model_version_id),
    anomaly_score           NUMERIC(6, 5) NOT NULL
                            CHECK (anomaly_score BETWEEN 0 AND 1),
    is_anomaly              BOOLEAN NOT NULL,
    threshold               NUMERIC(6, 5) NOT NULL
                            CHECK (threshold BETWEEN 0 AND 1),
    trigger_reason          VARCHAR(30) NOT NULL
                            CHECK (trigger_reason IN
                                   ('initial', 'feature_schema_changed',
                                    'new_model_version', 'manual')),
    feature_schema_version  VARCHAR(20) NOT NULL,
    preprocessing_version   VARCHAR(50),
    predicted_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_network_prediction_history_input UNIQUE
        (fragment_id, model_version_id, feature_schema_version)
);

CREATE INDEX IF NOT EXISTS ix_network_prediction_history_fragment_time
    ON network.fragment_prediction_history (fragment_id, predicted_at DESC);
CREATE INDEX IF NOT EXISTS ix_network_prediction_history_run
    ON network.fragment_prediction_history (run_id);

CREATE TABLE IF NOT EXISTS network.prediction_run_items (
    run_id          UUID NOT NULL
                    REFERENCES network.prediction_runs(run_id) ON DELETE CASCADE,
    fragment_id     VARCHAR(120) NOT NULL
                    REFERENCES network.fragments(fragment_id) ON DELETE CASCADE,
    status          VARCHAR(10) NOT NULL
                    CHECK (status IN ('success', 'skipped', 'failed')),
    trigger_reason  VARCHAR(30)
                    CHECK (trigger_reason IS NULL OR trigger_reason IN
                           ('initial', 'feature_schema_changed',
                            'new_model_version', 'manual')),
    error_message   TEXT,
    processed_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, fragment_id)
);

CREATE INDEX IF NOT EXISTS ix_network_prediction_run_items_status
    ON network.prediction_run_items (run_id, status);
