# Network ETL module

This package validates the TelecomTS parquet dataset and loads **metadata only**
into PostgreSQL. Features (187), labels, and file-grouped splits stay in
parquet (`data/network/telecomts_chunks.parquet`,
`data/network/splits/*.parquet`).

## Files

| File          | Responsibility                                                                                                                                   |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `config.py`   | Dataset/path constants and the single parquet contract: 17 metadata columns, 187 feature names, `FEATURE_SCHEMA_VERSION = "network-v1"`, split seed |
| `pipeline.py` | Reads parquet/splits, validates the data-quality gate, builds metadata frames (`datasets`, `source_files`, `fragments`) and collects issues        |
| `load.py`     | Idempotent upsert of the three metadata tables in FK order inside one transaction                                                                |
| `run.py`      | CLI: `--dry-run`, `--create-db`, `--init-db`, `--full`                                                                                           |

## What is loaded

PostgreSQL schema `network` gets 7 tables from `sql/01_schema.sql`:

- metadata: `network.datasets`, `network.source_files`, `network.fragments`;
- prediction layer (created now, filled later by `ml/network/batch_predict.py`):
  `network.prediction_runs`, `network.fragment_predictions`,
  `network.fragment_prediction_history`, `network.prediction_run_items`.

Feature/label tables (`fragment_features`, `fragment_anomaly_labels`,
`fragment_affected_kpis`, `kpis`, `anomaly_types`, `etl_issues`) are not created.
Prediction tables reuse the shared `ml.models` / `ml.model_versions` registry.
No network dictionaries or `ml.models` row are seeded by ETL; `train.py` creates
the `network_anomaly` model row when a version is registered.

## Data flow

```text
data/network/telecomts_chunks.parquet
  + data/network/splits/{train,validation,test}.parquet
  + data/TelecomTS/**/chunked.jsonl (sha256)
        -> pipeline.read_parquet / read_split_assignments
        -> build_network_frames (metadata frames only)
        -> run_checks (critical issues block load; warnings go to dry-run JSON)
        -> load.load_metadata (single transaction)
        -> network.datasets / network.source_files / network.fragments
```

## Validation gates

- Parquet columns must match the 204-column contract exactly (17 metadata + 187
  finite numeric features, `fragment_id` unique).
- Window timing: `round((end_time - start_time).total_seconds() * 10) + 1 == 128`
  at `sampling_rate_hz = 10`.
- Labels/duration/affected-KPI consistency is validated as a data-quality gate
  even though these columns are not loaded into PostgreSQL.
- Splits must cover every `fragment_id` exactly once; a source file may appear
  in only one split. `source_files.split_seed = 42`.
- Critical issues raise before any database write.

## Commands

`--init-db` initializes the base schema and seed data. Prediction-job tables
require the additional SQL scripts described in the
[backend setup](../../backend/README.md#run-the-stack).

```powershell
# Validate parquet/splits and write CSV previews + etl_summary.json (no DB)
python -m etl.network.run --dry-run

# Create database/schema (optional --create-db), then load metadata
python -m etl.network.run --create-db --init-db --full

# Re-run idempotently
python -m etl.network.run --full
```

Dry-run outputs go to `data/processed/network/`: `datasets.csv`,
`source_files.csv`, `fragments.csv`, `etl_issues.csv`, `etl_summary.json`.

## Boundaries

- Shared helpers come from `etl.shared` (`db.py`, `load.py`, `issues.py`).
- Customer `core.*`, `analytics.*`, `staging.import_batches`, and
  `core.data_change_log` are not used.
- There is no `--incremental` mode: windows are immutable and a repeated
  `--full` upserts by source keys.
