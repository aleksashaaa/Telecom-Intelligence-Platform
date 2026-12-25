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
  data. The split is done **by source file**: all windows from one file go to
  exactly one split/fold.
- The raw 128-point series are not stored in the parquet file. They can be
  reconstructed from the file name and window index (`file` + `chunk`).
- Metadata (`scenario`, `file`, `application`, `zone`, `mobility`,
  `congestion`) and anomaly descriptions (`anomaly_type`, duration, affected
  KPIs) **are not model features**. They are excluded from `X` and used only for
  analysis and validation.
- The split is file-grouped (random with seed 42), not chronological: synthetic
  timestamps overlap across files, so the split checks leakage from overlapping
  windows, not future-time generalization.

---

## 3. Storage contract

Features (187), labels, and splits stay in parquet:

- `data/network/telecomts_chunks.parquet` — 32,000 rows × 204 columns
  (17 metadata/target columns + 187 numeric features);
- `data/network/splits/{train,validation,test}.parquet` — file-grouped splits
  (23 / 5 / 5 files; 21,665 / 3,782 / 6,553 rows).

PostgreSQL stores:

- metadata in `network.datasets`, `network.source_files`, `network.fragments`
  (loaded by `python -m etl.network.run --full`);
- prediction layer in `network.prediction_runs`, `network.fragment_predictions`,
  `network.fragment_prediction_history`, `network.prediction_run_items`;
- model registry shared with customers in `ml.models` / `ml.model_versions`.

The single feature contract lives in `etl/network/config.py`
(`FEATURE_SCHEMA_VERSION = "network-v1"`); `ml/network/config.py` re-exports it
and adds model parameters.

---

## 4. Modules

| Module            | Responsibility                                                                                                                                                                                                                   |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `config.py`       | Re-exports the parquet feature contract; model/path constants (`MODEL_ID = "network_anomaly"`, `PREPROCESSING_VERSION = "sklearn-pipeline-v1"`, `RANDOM_STATE = 42`, `N_FOLDS = 5`, `TARGET_FPR = 0.01`, `SEARCH_ITERATIONS = 8`) |
| `build_dataset.py`| Converts local 128-point raw windows into the 204-column parquet table                                                                                                                                                           |
| `split.py`        | `assign_splits` / `write_splits`; reproduces file-grouped splits (seed 42, 8/2/2 anomalous, 15/3/3 normal) and optional `--verify-db` check against `network.source_files.split`                                               |
| `cv.py`           | `check_time_overlap` (one file cannot span splits/folds) and `build_grouped_folds` (whole-file folds balancing class and rows)                                                                                                   |
| `train.py`        | Reads only train/validation; grouped CV tuning; selects by validation PR-AUC; selects threshold (max recall at FPR ≤ 0.01, deterministic max-F1 fallback); refits on train+validation; saves artifacts; logs to MLflow and mirrors in PostgreSQL |
| `evaluate_test.py`| The only test-set consumer; writes `eval_<version>.json` with ranking/threshold metrics and per-`anomaly_type` breakdown; never changes aliases                                                                                  |
| `research_no_jamming.py`| Research-only experiment that removes Jamming from train/validation/test and reports model metrics plus Jamming-vs-normal/other univariate AUC; writes no production registry alias |
| `promote.py`      | Transactionally promotes a version to `champion` in PostgreSQL and MLflow with rollback of MLflow aliases                                                                                                                       |
| `batch_predict.py`| Reads parquet features + champion artifact; writes current predictions, history, run and run-item tables; supports reuse, `--force`, and `--retry-run`                                                                           |

---

## 5. Models, CV, threshold, and metrics

- Candidates: `LogisticRegression` (median impute + StandardScaler),
  `RandomForestClassifier` (median impute), `HistGradientBoostingClassifier`
  (median impute, early stopping), `ExtraTreesClassifier`,
  under-sampled Logistic Regression and SMOTE + HistGradientBoosting.
  LR, RF, ExtraTrees and HGB search class-weight settings.
- Tuning: `RandomizedSearchCV` with whole-file grouped folds and scoring
  `average_precision` (primary) + `roc_auc`; refit by PR-AUC.
- Selection on validation: highest PR-AUC (tie-break ROC-AUC).
- Threshold on validation: maximize recall subject to `FPR <= 0.01`; if no
  positive-recall threshold fits, fall back to max-F1 and record the reason in
  metadata. The chosen threshold is kept after refit on train+validation.
- Evaluation metrics: PR-AUC (`average_precision`), ROC-AUC, precision, recall,
  F1, FPR, confusion matrix, recall at target FPR.
- Test is isolated in `evaluate_test.py` and is never read by `train.py`.

---

## 6. Commands

```powershell
# Build dataset/splits if needed (local data only)
python -m ml.network.build_dataset
python -m ml.network.split

# Load network metadata into PostgreSQL, then verify split assignments
python -m etl.network.run --create-db --init-db --full
python -m ml.network.split --verify-db

# Train locally without MLflow/DB
python -m ml.network.train --no-mlflow --no-db

# Train, log to MLflow (if available) and mirror model version in PostgreSQL
python -m ml.network.train

# One-off test audit (uses saved threshold; no alias changes)
python -m ml.network.evaluate_test --version <model_version_id>

# Research-only: remove Jamming and compare non-Jamming anomaly detection
python -m ml.network.research_no_jamming

# Promote a validated version to champion
python -m ml.network.promote --version <model_version_id>

# Batch prediction (current champion; writes network.* prediction tables)
python -m ml.network.batch_predict
python -m ml.network.batch_predict --retry-run <run_uuid>
```

Artifacts are saved under `ml/artifacts/network/`:

- `network_anomaly.pkl` / `network_anomaly.json` — latest model and metadata;
- `versions/<model_version_id>.pkl` / `.json` — immutable versioned artifacts;
- `eval_<model_version_id>.json` — test evaluation report.

Research output is isolated under `ml/artifacts/network/research_no_jamming/`
and is not registered or promoted. It includes `report.json`,
`no_jamming_model.pkl`, and
`documentation/figures/fig_network_no_jamming_model_comparison.png`.

The first registered version becomes `champion` if no champion exists;
subsequent versions become `candidate` until promoted.

`notebooks/network/03_model_training.ipynb` mirrors the training workflow:
it reads train/validation only, shows grouped CV folds, selected parameters,
validation metrics, threshold rule, confusion matrix, and per-`anomaly_type`
error breakdown without touching `test.parquet`.

---

Prediction jobs and CLI batch predictions are recorded in PostgreSQL, not as
MLflow tracking runs. MLflow runs in this project are created by training.
See the [API job lifecycle](../../backend/README.md#prediction-job-lifecycle).

---

## 7. Leakage guardrails

- `X` is built only from the 187 columns in `FEATURE_COLUMNS`.
- `file`, `scenario`, timestamps, `anomaly_*`, `duration_*`,
  `n_affected_kpis`, `affected_kpis`, and `chunk` are never model inputs.
- `train.py` refuses to load `test.parquet`; `evaluate_test.py` is the only
  reader.
- Grouped folds keep all windows of one source file in the same part.
- `batch_predict.py` reads only `fragment_id` + `feature_list` from parquet; it
  never reads labels.
