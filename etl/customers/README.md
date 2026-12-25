# Customer ETL module

This package reads the three IBM Telco Excel files, cleans and normalizes them,
and loads customer data into PostgreSQL. Shared database and batch helpers live
in [`etl/shared`](../shared/README.md).

## Files

| File           | Responsibility                                                                                                                                                                                                      |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `config.py`    | Customer constants: source paths and files, raw columns, contract/payment lookups, product catalog and prices, feature versions and feature column lists                                                            |
| `pipeline.py`  | Reads the raw Excel files, validates columns, cleans values, builds `CoreFrames` (locations, customers, services, billing, status), and runs data-quality checks                                                    |
| `analytics.py` | Builds `analytics.customer_analytics` and `analytics.customer_churn_features`, computes `monthly_adjustments`, applies the feature hash from `ml.shared.feature_hash`, and rebuilds analytics for changed customers |
| `load.py`      | Loads normalized frames into `core.*` and `staging.*`, records import batches and issues, and manages `core.data_change_log` (including simulated customer changes)                                                 |
| `run.py`       | CLI entry point for schema initialization, full load, incremental load, dry-run, and change simulation                                                                                                              |

## Data flow

```text
data/customer_raw/*.xlsx
  -> pipeline.py (clean + check)
  -> CoreFrames
  -> load.py -> staging.import_batches / staging.etl_issues / core.*
  -> analytics.py (from core rows)
  -> analytics.customer_analytics + analytics.customer_churn_features
```

On a full load, `run.py` creates an import batch, loads core data, rebuilds both
analytics tables, records initial change-log rows, and marks the batch as
finished. On an incremental load, it reads pending rows from
`core.data_change_log`, rebuilds analytics only for the affected customers, and
marks each change as `Processed` or `Failed`.

## Commands

`--init-db` initializes the base schema and seed data. Prediction-job tables
require the additional SQL scripts described in the
[backend setup](../../backend/README.md#run-the-stack).

```powershell
# Preview cleaned CSV files without PostgreSQL
python -m etl.customers.run --dry-run

# Create the database/schema (--create-db is optional) and load all data
python -m etl.customers.run --create-db --init-db --full

# Process pending customer changes
python -m etl.customers.run --incremental

# Simulate a customer change, then process it
python -m etl.customers.run --simulate-change <customer_id>
python -m etl.customers.run --incremental
```

## Boundaries

- Customer-specific constants and transformations stay in this package.
- Generic database, batch insert/upsert, project path, and issue collection
  helpers are imported from `etl.shared`.
- Feature hashing is imported from `ml.shared.feature_hash`, so ETL and batch
  prediction use the same canonical hash.
