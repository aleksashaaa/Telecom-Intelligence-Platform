# Telecom Intelligence Platform

This project is an internal analytics platform for a telecom provider. It has
two areas:

- **Customer Analytics**: customer profiles, services, billing, churn features,
  predictions, and model management.
- **Network Analytics**: network KPIs and anomaly detection using TelecomTS.

Customer Analytics contains: It loads and cleans three IBM Telco
Customer Churn XLSX files, stores normalized data in PostgreSQL, updates
analytics incrementally, trains churn models with MLflow, and runs batch
predictions.

## Project layout

```text
data/customer_raw/              Source XLSX files
data/processed/                 Generated ETL, split, and pricing outputs
documentation/
  ERD_BSS.drawio                Original entity relationship diagram
sql/
  01_schema.sql                 Database schemas, tables, constraints, indexes
  02_seed.sql                   Lookup tables and product catalog
  03_checks.sql                 Read-only checks after loading data
etl/
  config.py                     Source columns, lookups, products, prices, features
  pipeline.py                   Read and clean XLSX files; build core tables
  analytics.py                  Build customer analytics and churn features
  load.py                       Upserts, batch audit, and change log
  db.py                         Database connection and SQL setup
  run.py                        CLI for dry-run, setup, full, and incremental loads
  issues.py                     Data quality issue collection
ml/
  feature_hash.py               Stable SHA-256 hash of model features
notebooks/
  customers/
    01_raw_eda.ipynb              Explore raw data
    02_pricing_regression.ipynb   Estimate product prices
    03_ml_eda.ipynb               Explore training data
    04_model_training.ipynb       Demonstrate model training
    Untitled.ipynb                Older user notebook
```

## Quick start

Run these commands in PowerShell:

```powershell
pip install -r requirements.txt
Copy-Item .env.example .env

# 1. Run ETL without a database. Output goes to data/processed/.
python -m etl.run --dry-run

# 2. Create the database and schema.
python -m etl.run --create-db --init-db

# 3. Load all data.
python -m etl.run --full

# 4. Check the loaded data.
psql -U postgres -d telecom_intelligence -f sql/03_checks.sql
```

The `--dry-run` command writes these files to `data/processed/`:

- `core/*.csv`: normalized core tables;
- `customer_analytics.csv` and `customer_churn_features.csv`;
- `etl_issues.csv` and `etl_summary.json`.

## Data layers

| Layer | Purpose |
|---|---|
| `staging` | Stores import batches and ETL issues. Raw rows are not stored. |
| `core` | Normalized operational data, lookup tables, and the change log. |
| `analytics` | Customer dashboard data and churn model features. |
| `ml` | MLflow model metadata, current predictions, prediction history, and run status. |

### Core tables

- `core.locations`: ZIP code, country, state, city, and coordinates.
- `core.customers`: customer profile, contract, payment method, internet type,
  `unlimited_data`, and `referrals`.
- `core.contract_types` and `core.payment_methods`: lookup tables.
- `core.product_catalog`: products and estimated prices.
- `core.service_instances`: active customer services; `monthly_price` is a
  snapshot of the catalog price.
- `core.customer_billing`: charges, refunds, revenue, `monthly_adjustments`,
  `avg_mothly_long_dist`, and `"avg_monthly_GB"`.
- `core.status`: satisfaction, customer status, churn category and reason, and
  CLTV.
- `core.data_change_log`: events for incremental ETL.

`analytics.customer_analytics` has one wide row per customer for dashboards.
`analytics.customer_churn_features` holds model inputs, `target_churn`, and
`feature_hash`. The target is `1` for `Churned` and `0` for `Stayed` or `Joined`.
If a customer has no `core.status` row, the target is `NULL` because the outcome
is unknown. Training splits include only labeled customers. Unlabeled customers
remain available for batch prediction.

## Incremental processing

1. The backend saves a customer update and a `core.data_change_log` event in the
   same database transaction.
2. Incremental ETL processes pending events and updates only affected analytics
   and feature rows.
3. A CSR can start a batch prediction job. The job compares each customer's
   `feature_hash` and model version with the latest successful prediction, then
   recalculates only predictions that need updating.

The source data is a static Q3 snapshot, so updates are simulated:

```powershell
python -m etl.run --simulate-change <customer_id>
```

This command adds a pending change event.


## Important model notes

These fields are deliberately excluded from model inputs:

- `churn_label` and `churn_value`: they are target values.
- `churn_score`: its source and calculation time are not confirmed.
- `churn_category`, `churn_reason`, and `status`: they reveal the outcome.
- `CLTV`: its source and calculation time are not confirmed.
- `satisfaction_score`: use it only if it is known to be available at prediction
  time.

The ML pipeline creates the train/test split and fits the imputer, encoder, and
scaler. ETL does not do this preprocessing.