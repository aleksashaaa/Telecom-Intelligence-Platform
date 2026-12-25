# Customer ML (churn) — what it does today

---

## 1. Task

Predict whether a customer will **leave** (churn), i.e. the probability that
the customer stops using the services.

- Binary classification: `1` — the customer churned, `0` — stayed.
- The model outputs a probability between `0` and `1`.
- The probability is mapped to a risk level:
  - `< 0.30` — `Low`;
  - `0.30–0.60` — `Medium`;
  - `>= 0.60` — `High`.

---

## 2. Where the data comes from

The ETL first loads data from three Excel files into PostgreSQL (`core.*`), then
builds the feature table `analytics.customer_churn_features`.

For every customer it contains:

- 29 candidate features (gender, tenure, contract, services, payments, etc.);
- `target_churn` — the label for training (`1/0`), `NULL` when the outcome is
  not known yet;
- `feature_schema_version` and `feature_hash` — the feature version and a hash
  of the values.

The model uses the **27 final features**. Two features (`total_revenue`,
`avg_mothly_long_dist`) stay in the table for analysis but are not model
inputs.

Important: customers without a known `target_churn` **do not participate in
training**, but they can still receive predictions.

---

## 3. How it works step by step

```mermaid
flowchart TD
    A["analytics.customer_churn_features"] --> B["split.py<br/>70 / 15 / 15"]
    B --> C["train.py<br/>4 models + hyperparameter search"]
    C --> D["Best model<br/>validation ROC-AUC"]
    D --> E["Save artifacts<br/>ml/artifacts/"]
    D --> F["MLflow<br/>runs + registry"]
    D --> G["PostgreSQL<br/>ml.models / model_versions"]
    G --> H["promote.py<br/>candidate → champion"]
    H --> I["batch_predict.py<br/>customer predictions"]
    I --> J["ml.churn_predictions<br/>history + runs"]
```

### Step 1. Splitting the data

File: `ml/customers/split.py`.

- Reads `analytics.customer_churn_features`.
- Removes customers with an empty `target_churn`.
- Splits the data into three parts:
  - **train** — 70%, used for training;
  - **validation** — 15%, used to select the best model;
  - **test** — 15%, used once at the end for final evaluation.
- The split is stratified: the share of churned customers is preserved in every
  part.
- The result is saved to `data/processed/splits/*.parquet`.

### Step 2. Training and model selection

File: `ml/customers/train.py`.

Four models are compared:

1. Logistic Regression;
2. Support Vector Machine (SVC);
3. Random Forest;
4. HistGradientBoosting.

How the best model is chosen:

- Each model is tuned with 3-fold cross-validation on train.
- 10 random hyperparameter combinations are sampled.
- ROC-AUC and Average Precision (PR-AUC) are computed.
- Within each model, the best parameters are chosen by ROC-AUC.
- The models are then compared on validation by ROC-AUC.
- The winner is refit on `train + validation`.
- It is evaluated once on `test`.

Preprocessing (imputation, scaling, one-hot encoding) is part of each model
pipeline, so it does not peek at validation/test.

### Step 3. Saving and registry

After training, the following files are saved:

- `ml/artifacts/churn_model.pkl` — the latest model;
- `ml/artifacts/churn_model.json` — metadata: features, metrics, parameters;
- `ml/artifacts/versions/<version_id>.pkl/.json` — a versioned copy.

In addition:

- **MLflow** (if available) logs parameters, metrics, files, and the model.
- **PostgreSQL** (`ml.models`, `ml.model_versions`) mirrors the versions:
  which version is `champion` and which is `candidate`.
- The first trained model becomes `champion`.
- Later models become `candidate` until they are promoted manually.

### Step 4. Promotion

File: `ml/customers/promote.py`.

The command `python -m ml.customers.promote --version <version_id>` promotes
the selected version to `champion`. The alias is updated in both PostgreSQL and
MLflow; if an error occurs, a rollback is attempted.

### Step 5. Batch prediction

File: `ml/customers/batch_predict.py`.

It loads the current `champion` by default and scores customers. An API job
can instead select a specific registered version:

- no prediction for the customer yet → compute (`initial`);
- model version changed → recompute (`new_model_version`);
- customer features changed → recompute (`data_changed`);
- nothing changed → skip (`skipped`);
- with `--force` → recompute everything (`manual`).

How it detects feature changes: it compares `feature_hash` from the feature
table with the hash of the last successful prediction. Changes in the two
columns excluded from the model do not trigger recomputation.

Results are written to:

- `ml.churn_predictions` — the current prediction per customer (one row per
  customer);
- `ml.churn_prediction_history` — prediction history;
- `ml.prediction_runs` — info about the run;
- `ml.prediction_run_items` — per-customer status.

If something fails, the previous successful prediction is preserved: the error
is written to run items, and the customer can be retried with `--retry-run`.

---

Prediction jobs and CLI batch predictions are recorded in PostgreSQL, not as
MLflow tracking runs. MLflow runs in this project are created by training.
See the [API job lifecycle](../../backend/README.md#prediction-job-lifecycle).

---

## 4. Plain-language map: what lives where

| What                      | Where                                           |
| ------------------------- | ----------------------------------------------- |
| Customer features         | `analytics.customer_churn_features`             |
| Reporting table           | `analytics.customer_analytics`                  |
| Model files               | `ml/artifacts/*.pkl`, `ml/artifacts/*.json`     |
| Model version information | `ml.models`, `ml.model_versions`                |
| Current predictions       | `ml.churn_predictions`                          |
| Prediction history        | `ml.churn_prediction_history`                   |
| Batch prediction runs     | `ml.prediction_runs`, `ml.prediction_run_items` |
| Model tracking/registry   | MLflow (`http://localhost:5000`)                |

---

## 5. Things worth knowing

- **The model trains on CPU**: standard scikit-learn models are used.
- **Predictions and training are separate steps**. Changing customer data or
  promoting a model does not trigger batch prediction automatically.
- **Retraining is also separate**: `python -m ml.customers.train`.
- **PostgreSQL is the source of truth for champion selection**: even when a
  model is loaded from MLflow, the application checks which version is the
  champion in the database first.
- **MLflow is optional**: if it is unavailable, the model is still trained and
  saved locally.
- **`test` is not used to select the model** — only for final evaluation.

---

## 6. Main commands

```powershell
# split the data
python -m ml.customers.split

# train and register the model
python -m ml.customers.train

# promote a version to champion
python -m ml.customers.promote --version <model_version_id>

# run batch predictions
python -m ml.customers.batch_predict

# retry failed customers
python -m ml.customers.batch_predict --retry-run <run_uuid>
```
