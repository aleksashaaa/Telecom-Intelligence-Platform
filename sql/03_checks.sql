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
