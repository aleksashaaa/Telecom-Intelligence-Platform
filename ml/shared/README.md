# Shared ML infrastructure

Domain-independent ML helpers reused by all model domains (`ml/customers`,
`ml/network`, and future models). Nothing here imports domain-specific configs
or contains customer/network defaults.

## Modules

| Module             | Responsibility                                                                                |
| ------------------ | --------------------------------------------------------------------------------------------- |
| `feature_hash.py`  | Canonical feature serialization and SHA-256 hashing for detecting changed model inputs        |
| `sync_registry.py` | PostgreSQL helpers for `ml.models` / `ml.model_versions` metadata, model locking, and aliases |
| `mlflow.py`        | MLflow tracking URI resolution and registered-model alias updates                             |

## `feature_hash.py`

Builds a deterministic hash over the columns in a model feature schema:

- only the supplied feature columns participate;
- columns are sorted by name before serialization;
- values are normalized to JSON primitives (`bool`, `int`, `float`, `str`,
  `None`); `NaN` becomes `None`, floats are rounded to 6 decimals, and
  timestamps use ISO format;
- serialization is UTF-8 JSON with sorted keys and compact separators;
- the hash is a 64-character SHA-256 hex digest.

The feature schema version and preprocessing version are stored alongside the
hash, not inside it. The hash is used where feature values can change over time,
for example customer churn features: ETL writes it, and batch prediction compares
it to reuse an unchanged prediction. Immutable network windows do not use a
value-based hash; they use `feature_schema_version` instead.

Functions:

- `canonical_features(row, columns)` — dict with normalized values in sorted
  column order;
- `serialize_features(row, columns)` — canonical JSON string;
- `compute_feature_hash(row, columns)` — SHA-256 hex digest for one row;
- `add_feature_hash(frame, columns, output_column="feature_hash")` — returns a
  copy of the DataFrame with a hash column.

```python
from ml.shared.feature_hash import add_feature_hash, compute_feature_hash

row_hash = compute_feature_hash(row, ["age", "contract_type"])
hashed = add_feature_hash(frame, feature_columns)
```

## `sync_registry.py`

PostgreSQL-side mirror of the MLflow registry. All functions take an explicit
`model_id`; callers pass their domain constants. Functions only execute SQL and
do not touch MLflow.

- `ensure_model(conn, model_id, name, mlflow_model_name, model_type="sklearn")`
  — inserts or updates the `ml.models` row;
- `upsert_model_version(...)` — inserts or updates `ml.model_versions`
  (`feature_list` is stored as JSONB; an existing non-null `mlflow_version` is
  preserved when the new value is `NULL`);
- `lock_model(conn, model_id)` — `SELECT ... FOR UPDATE` on the model row to
  serialize alias changes inside a transaction;
- `set_alias(conn, model_version_id, alias, model_id)` — sets `candidate` or
  `champion` (or clears the alias with `None`), clears the previous version with
  the same alias, keeps `is_active = TRUE` only for `champion`, and updates
  `activated_when`;
- `get_champion(conn, model_id)` / `get_latest_version(conn, model_id)` — return
  a version joined with model metadata, or `None`;
- `get_alias_version(conn, alias, model_id)` — MLflow version mapped to an alias;
- `get_registered_version(conn, mlflow_version, model_id)` — existing version
  row for an MLflow version;
- `list_versions(conn, model_id)` — version metadata ordered newest first.

The partial unique indexes in `sql/01_schema.sql` enforce at most one
`champion` and one `candidate` per `model_id`. Cross-registry changes (PostgreSQL

- MLflow) are orchestrated by the caller, including rollback of the MLflow alias
  if the PostgreSQL transaction fails.

```python
from ml.shared.sync_registry import ensure_model, lock_model, set_alias, upsert_model_version

with engine.begin() as conn:
    ensure_model(conn, "churn_model", "Telco Churn Model", "telco_churn")
    lock_model(conn, "churn_model")
    upsert_model_version(
        conn,
        model_id="churn_model",
        model_version_id="churn_model-...",
        mlflow_version=mlflow_version,
        mlflow_run_id=run_id,
        feature_list=feature_columns,
        feature_version="v2",
        preprocessing_version="sklearn-column-transformer-v1",
    )
    set_alias(conn, "churn_model-...", "candidate", "churn_model")
```

## `mlflow.py`

- `mlflow_tracking_uri()` — loads `.env` from the project root (if available)
  and returns `MLFLOW_TRACKING_URI`; defaults to the local `mlruns` directory as
  a file URI;
- `set_mlflow_alias(model_name, alias, mlflow_version)` — sets the alias to the
  given MLflow version, or removes it when `mlflow_version` is `None`.

```python
from ml.shared.mlflow import mlflow_tracking_uri, set_mlflow_alias

mlflow.set_tracking_uri(mlflow_tracking_uri())
set_mlflow_alias("telco_churn", "champion", "3")
```

## Boundaries

- Keep reusable, model-agnostic infrastructure here.
- Keep domain constants, feature schemas, training logic, and artifact paths in
  `ml/customers` or `ml/network`.
- Do not add customer/network defaults (`model_id`, model names, feature
  versions) as implicit constants in this package.
