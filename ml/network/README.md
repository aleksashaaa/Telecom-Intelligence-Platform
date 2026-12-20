# Network ML (TelecomTS) — what it does today

## 1. Task

Given a window of network measurements, determine **whether there is an
anomaly** in the network.

- One window = 128 consecutive measurements at 10 Hz (about 12.7 s).
- Each window has 18 KPIs: 16 numeric (RSRP, BLER, MCS, traffic, PRB, etc.) and
  2 protocol KPIs (`UL_Protocol`, `DL_Protocol`).
- Target: `anomaly_exists` — a binary `0/1` label.
- The data has 32,000 windows from 33 files, 1,235 anomalies (~3.86%), and 11
  anomaly types (Jamming, Antenna Failure, Congestion, etc.).
- The classes are strongly imbalanced, so accuracy alone is not enough: PR-AUC,
  recall at a bounded FPR, F1, and the confusion matrix matter.

---

## 2. Data characteristics

- Windows **overlap** by about 75%. Adjacent rows are not independent examples;
  they are slices of the same time interval.
- Therefore rows must not be randomly split into train/test — that would leak
  data. The split must be done **by source file**: all windows from one file go
  to exactly one split.
- The raw 128-point series are not stored in the parquet file. They can always
  be reconstructed from the file name and window index (`file` + `chunk`).
- Metadata (`scenario`, `file`, `application`, `zone`, `mobility`,
  `congestion`) and anomaly descriptions (`anomaly_type`, duration, affected
  KPIs) **are not model features**. They are used for analysis and validation,
  not training, otherwise the model would see the answer.

---

## 3. What exists in the current branch

Network ML is currently at the stage of **dataset preparation, splits, and
EDA**. Model training, the registry, and batch prediction are not part of the
current working tree yet.

### 3.1 Dataset build

File: `ml/network/build_dataset.py`.

What it does:

1. Reads all 33 `chunked.jsonl` files from `data/TelecomTS`.
2. Turns each window (128 points) into one flat row.
3. Saves `data/network/telecomts_chunks.parquet`:
   - 32,000 rows;
   - 204 columns = 17 metadata/target + 187 numeric features.

Which features are produced:

- shipped statistics from the dataset: `mean`, `trend`, `periodicity`;
- computed from the 128 points: `std`, `min`, `p05`, `p50`, `p95`, `max`,
  `range`, `zero_share`, `first`, `last`;
- protocol shares TCP/UDP/other/missing for UL and DL;
- duplicates and constants removed: `PRBs_DL_Current`, `PRBs_UL_Current`,
  `variance`, plus `zero_share` for `RSRP`, `UL_NPRB`, `UL_SNR`;
- total: 14 numeric KPIs + 2 protocol KPIs = 187 features.

### 3.2 Train / validation / test split

File: `ml/network/create_splits.py`.

- Groups windows by source file.
- Anomalous and normal files are split separately so every split contains both
  classes:
  - anomalous files: 8 train / 2 validation / 2 test;
  - normal files: 15 train / 3 validation / 3 test;
- The seed is fixed (`42`), so the result is reproducible.
- Writes `data/network/splits/train.parquet`, `validation.parquet`, and
  `test.parquet`.

### 3.3 EDA notebooks

- `notebooks/network/01_eda_network.ipynb` — raw data exploration: quality,
  missing values, timing, window overlap, class balance, anomaly types, KPI
  behavior during anomalies.
- `notebooks/network/02_ml_eda.ipynb` — EDA on the train split:
  feature distributions, class balance, correlations, constants, rules for
  excluding metadata from features, 187 candidates.

---

## 4. Next steps for the ML pipeline

Following the customer part, the plan is:

```mermaid
flowchart TD
    A["33 x chunked.jsonl"] --> B["build_dataset.py<br/>32,000 windows x 187 features"]
    B --> C["create_splits.py<br/>split by file"]
    C --> D["train.py<br/>tuning and model training"]
    D --> E["MLflow + ml.model_versions<br/>champion / candidate"]
    E --> F["batch_predict.py<br/>score and is_anomaly per window"]
    F --> G["network.fragment_predictions<br/>history and runs"]
```

Planned model behavior:

- trained on 187 numeric features;
- metadata, target, and anomaly descriptions excluded;
- metrics: PR-AUC / average precision, recall at a target FPR, F1;
- validation and tuning account for file grouping;
- threshold selected on validation;
- the model registry reuses the shared `ml.models` and `ml.model_versions`.

---

## 5. Does network data need ETL?

**Yes, it does.** It just looks different from the customer ETL.

### Customer ETL

```text
3 Excel files
  → cleaning and normalization
  → core.* (customers, services, billing, statuses)
  → analytics.customer_churn_features
```

### Network ETL

```text
33 chunked.jsonl (raw windows)
  → window parsing and feature computation (build_dataset.py)
  → quality checks
  → split by file (create_splits.py)
  → load into PostgreSQL schema network
  → network.fragments / fragment_features / labels
```

What exists now:

- **Extract + Transform**: `build_dataset.py` — reads JSONL and turns windows
  into a feature table;
- **Split**: `create_splits.py` — decides which files go to
  train/validation/test;
- **EDA**: two notebooks.

What is still missing for a complete ETL:

1. **PostgreSQL loader** — load `network.datasets`, `source_files`,
   `fragments`, `fragment_features`, `fragment_anomaly_labels`,
   `anomaly_affected_kpis`.
2. **Quality checks** — 204 columns, 187 features, unique `fragment_id`, no
   NaN/inf, valid split, consistent labels (duration, affected KPIs, anomaly
   types).
3. **Single CLI command** — e.g. `python -m etl.network.run --full`.
4. **Persist the split in the database** — the `split` column in
   `network.source_files`, so training always reads the same split.

Why ETL is needed even though the data is currently static:

- one source of truth in the database for training, batch prediction, and a
  future dashboard;
- fixed split and feature version — reproducibility;
- metadata/labels separated from features — leakage protection;
- new files/windows can be added idempotently by file `sha256`;
- quality checks prevent silently training on broken data.

### What can be reused in the network ETL

- `etl/shared/db.py` — engine, `DATABASE_URL`, SQL initialization;
- `etl/shared/load.py` — `insert_df`, `upsert_df` (batch inserts/upserts);
- `etl/shared/issues.py` — data-quality issue collection pattern;
- `etl/network/` — package for the future network loader and config;
- `ml/network/build_dataset.py` and `create_splits.py` — ready-made
  Extract/Transform/Split steps.

Not reused:

- `etl/customers/config.py` — contains the customer Excel columns;
- `etl/customers/pipeline.py` — cleans customer Excel files;
- `etl/customers/analytics.py` — builds customer reporting tables.

For network, add a separate config (`etl/network/config.py` or
`ml/network/config.py`) and a separate loader that writes to the `network`
schema.

---

## 6. Summary

- **Customer ML** already has: split, training, model selection, MLflow,
  registry, promotion, batch prediction, history, and retry.
- **Network ML** currently has: building the window dataset with 187 features,
  file-based splitting, and EDA.
- **Network ETL is needed**: the Extract/Transform/Split steps already exist in
  `ml/network/`; what remains is the PostgreSQL loader, quality checks, and a
  single CLI.
- Next steps: approve the ERD in `network_erd.md`, write the `network` SQL
  schema, implement the loader and checks, then training and batch prediction.
