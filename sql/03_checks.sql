-- 03_checks.sql
-- Post-load checks. Run with:
--   psql -U postgres -d telecom_intelligence -f sql/03_checks.sql
-- Every query should return zero rows in the "problems" sections.

\echo '=== Row counts ==='
SELECT 'core.customers' AS object, count(*) FROM core.customers
UNION ALL SELECT 'core.locations', count(*) FROM core.locations
UNION ALL SELECT 'core.service_instances', count(*) FROM core.service_instances
UNION ALL SELECT 'core.customer_billing', count(*) FROM core.customer_billing
UNION ALL SELECT 'core.status', count(*) FROM core.status
UNION ALL SELECT 'core.data_change_log', count(*) FROM core.data_change_log
UNION ALL SELECT 'analytics.customer_analytics', count(*) FROM analytics.customer_analytics
UNION ALL SELECT 'analytics.customer_churn_features', count(*) FROM analytics.customer_churn_features
UNION ALL SELECT 'ml.churn_predictions', count(*) FROM ml.churn_predictions
UNION ALL SELECT 'ml.churn_prediction_history', count(*) FROM ml.churn_prediction_history
ORDER BY object;

\echo '=== Missing related rows (must be empty; status is optional) ==='
-- core.status is optional: an active customer without an observed outcome has
-- no status row yet. Billing, analytics and feature rows are still required.
SELECT c.customer_id
FROM core.customers c
LEFT JOIN core.customer_billing b ON b.customer_id = c.customer_id
LEFT JOIN analytics.customer_analytics a ON a.customer_id = c.customer_id
LEFT JOIN analytics.customer_churn_features f ON f.customer_id = c.customer_id
WHERE b.customer_id IS NULL
   OR a.customer_id IS NULL
   OR f.customer_id IS NULL;

\echo '=== Status coverage (informational) ==='
SELECT count(*) FILTER (WHERE s.customer_id IS NULL) AS unlabeled_status,
       count(*) FILTER (WHERE s.status = 'Churned') AS churned,
       count(*) FILTER (WHERE s.status IN ('Stayed', 'Joined')) AS not_churned
FROM core.customers c
LEFT JOIN core.status s ON s.customer_id = c.customer_id;

\echo '=== Unknown product references (must be empty) ==='
SELECT si.service_instance_id, si.product_id
FROM core.service_instances si
LEFT JOIN core.product_catalog p ON p.product_id = si.product_id
WHERE p.product_id IS NULL;

\echo '=== monthly_adjustments consistency (must be empty) ==='
SELECT b.customer_id,
       b.monthly_charge,
       COALESCE(SUM(si.monthly_price), 0) AS services_sum,
       b.monthly_adjustments,
       b.monthly_charge - COALESCE(SUM(si.monthly_price), 0) AS expected
FROM core.customer_billing b
LEFT JOIN core.service_instances si ON si.customer_id = b.customer_id
GROUP BY b.customer_id, b.monthly_charge, b.monthly_adjustments
HAVING abs(b.monthly_adjustments - (b.monthly_charge - COALESCE(SUM(si.monthly_price), 0))) > 0.01;

\echo '=== Feature target balance ==='
SELECT COALESCE(target_churn::text, 'unknown') AS target_churn,
       count(*) AS customers
FROM analytics.customer_churn_features
GROUP BY target_churn
ORDER BY target_churn NULLS LAST;

\echo '=== Feature hash sanity (must be empty) ==='
SELECT customer_id, feature_hash
FROM analytics.customer_churn_features
WHERE feature_hash !~ '^[0-9a-f]{64}$';

\echo '=== Status vs target consistency (must be empty) ==='
-- NULL target_churn exactly when there is no status row; otherwise target must
-- match the status ('Churned' -> 1, 'Stayed'/'Joined' -> 0).
SELECT f.customer_id, f.target_churn, s.status
FROM analytics.customer_churn_features f
LEFT JOIN core.status s ON s.customer_id = f.customer_id
WHERE (s.customer_id IS NULL AND f.target_churn IS NOT NULL)
   OR (
       s.customer_id IS NOT NULL
       AND f.target_churn IS DISTINCT FROM
           CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END
   );

\echo '=== Champion uniqueness (must be empty) ==='
SELECT model_id, count(*) AS champions
FROM ml.model_versions
WHERE alias = 'champion'
GROUP BY model_id
HAVING count(*) > 1;

\echo '=== Predictions without feature rows (must be empty) ==='
SELECT p.customer_id
FROM ml.churn_predictions p
LEFT JOIN analytics.customer_churn_features f ON f.customer_id = p.customer_id
WHERE f.customer_id IS NULL;

\echo '=== Current prediction not present in history (must be empty) ==='
SELECT p.customer_id
FROM ml.churn_predictions p
LEFT JOIN ml.churn_prediction_history h
       ON h.customer_id = p.customer_id
      AND h.model_version_id = p.model_version_id
      AND h.feature_hash = p.feature_hash
WHERE h.prediction_id IS NULL;

-- --------------------------------------------------------------------------
-- network metadata and predictions
-- --------------------------------------------------------------------------

\echo '=== Network row counts ==='
SELECT 'network.datasets' AS object, count(*) FROM network.datasets
UNION ALL SELECT 'network.source_files', count(*) FROM network.source_files
UNION ALL SELECT 'network.fragments', count(*) FROM network.fragments
UNION ALL SELECT 'network.fragment_predictions', count(*) FROM network.fragment_predictions
UNION ALL SELECT 'network.fragment_prediction_history', count(*) FROM network.fragment_prediction_history
UNION ALL SELECT 'network.prediction_runs', count(*) FROM network.prediction_runs
UNION ALL SELECT 'network.prediction_run_items', count(*) FROM network.prediction_run_items
ORDER BY object;

\echo '=== Network source_files invalid split (must be empty) ==='
SELECT file_path, split
FROM network.source_files
WHERE split NOT IN ('train', 'validation', 'test');

\echo '=== Network source_files in several splits (must be empty) ==='
SELECT file_path, count(DISTINCT split) AS splits
FROM network.source_files
GROUP BY file_path
HAVING count(DISTINCT split) > 1;

\echo '=== Network source_files window counts vs fragments (must be empty) ==='
SELECT sf.file_path, sf.n_windows, count(f.fragment_id) AS loaded_windows
FROM network.source_files sf
LEFT JOIN network.fragments f ON f.file_path = sf.file_path
GROUP BY sf.file_path, sf.n_windows
HAVING sf.n_windows <> count(f.fragment_id);

\echo '=== Network fragments without dataset or source file (must be empty) ==='
SELECT f.fragment_id
FROM network.fragments f
LEFT JOIN network.datasets d ON d.dataset_id = f.dataset_id
LEFT JOIN network.source_files sf ON sf.file_path = f.file_path
WHERE d.dataset_id IS NULL
   OR sf.file_path IS NULL;

\echo '=== Network source_files without dataset (must be empty) ==='
SELECT sf.file_path
FROM network.source_files sf
LEFT JOIN network.datasets d ON d.dataset_id = sf.dataset_id
WHERE d.dataset_id IS NULL;

\echo '=== Network fragments invalid time window (must be empty) ==='
SELECT fragment_id, start_time, end_time, sampling_rate_hz, num_timesteps
FROM network.fragments
WHERE end_time < start_time
   OR sampling_rate_hz <= 0
   OR num_timesteps <= 0;

\echo '=== Network prediction tables missing references (must be empty) ==='
SELECT 'fragment_predictions' AS source, p.fragment_id AS identifier
FROM network.fragment_predictions p
LEFT JOIN network.fragments f ON f.fragment_id = p.fragment_id
LEFT JOIN ml.model_versions mv ON mv.model_version_id = p.model_version_id
WHERE f.fragment_id IS NULL OR mv.model_version_id IS NULL
UNION ALL
SELECT 'fragment_prediction_history', h.prediction_id::text
FROM network.fragment_prediction_history h
LEFT JOIN network.fragments f ON f.fragment_id = h.fragment_id
LEFT JOIN ml.model_versions mv ON mv.model_version_id = h.model_version_id
LEFT JOIN network.prediction_runs r ON r.run_id = h.run_id
WHERE f.fragment_id IS NULL
   OR mv.model_version_id IS NULL
   OR r.run_id IS NULL
UNION ALL
SELECT 'prediction_run_items', i.run_id::text || ':' || i.fragment_id
FROM network.prediction_run_items i
LEFT JOIN network.prediction_runs r ON r.run_id = i.run_id
LEFT JOIN network.fragments f ON f.fragment_id = i.fragment_id
WHERE r.run_id IS NULL OR f.fragment_id IS NULL;

\echo '=== Network prediction decision vs threshold (must be empty) ==='
SELECT 'fragment_predictions' AS source, fragment_id
FROM network.fragment_predictions
WHERE is_anomaly IS DISTINCT FROM (anomaly_score >= threshold)
UNION ALL
SELECT 'fragment_prediction_history', prediction_id::text
FROM network.fragment_prediction_history
WHERE is_anomaly IS DISTINCT FROM (anomaly_score >= threshold);

\echo '=== Network current prediction not present in history (must be empty) ==='
SELECT p.fragment_id
FROM network.fragment_predictions p
LEFT JOIN network.fragment_prediction_history h
       ON h.fragment_id = p.fragment_id
      AND h.model_version_id = p.model_version_id
      AND h.feature_schema_version = p.feature_schema_version
WHERE h.prediction_id IS NULL;

\echo '=== Network finished prediction runs counter mismatch (must be empty) ==='
SELECT run_id, status, total_fragments, processed, skipped, failed
FROM network.prediction_runs
WHERE status <> 'running'
  AND processed + skipped + failed <> total_fragments;
