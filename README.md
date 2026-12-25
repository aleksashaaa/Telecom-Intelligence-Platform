# Telecom Intelligence Platform

This project helps a telecom provider understand its customers and network.

- **Customer Analytics** cleans customer data, builds reports, and predicts
  customer churn.
- **Network Analytics** uses TelecomTS data to explore network KPIs and
  unusual patterns.

The customer data comes from IBM Telco Churn Excel files. PostgreSQL stores the
data. The MLflow server tracks trained models.

## End-to-end architecture

The customer workflow moves from source files to database tables, trained
models, and predictions:

```mermaid
flowchart TD
    A[Customer Excel files] --> B[ETL: clean and check data]
    P[Pricing notebook] --> Q[Estimated service prices]
    Q --> R[ETL config and SQL seed]
    R --> C[(PostgreSQL core tables)]
    B --> C
    C --> D[Analytics and churn features]
    D --> E[Train, validation, and test splits]
    E --> F[Cross-validation and model selection]
    F --> G[MLflow tracking and model registry]
    G --> H[(PostgreSQL model registry mirror)]
    D --> I[Batch prediction]
    H --> I
    I --> J[(Current predictions and history)]
    K[Customer change event] --> L[Incremental ETL]
    L --> D
```

In short:

1. ETL reads, cleans, and checks the source files.
2. Clean rows go into normalized PostgreSQL tables.
3. Analytics joins the tables and builds one row per customer, including model
   features and a churn target when the outcome is known.
4. A separate notebook estimates service prices. ETL uses the reviewed prices
   when it builds the product catalog.
5. Training compares four churn models and registers the selected model.
6. Batch prediction scores customers and saves current results and history.
7. Later customer changes can update only affected analytics and predictions.

## What the project does

1. Reads and cleans customer data.
2. Saves customer, service, and billing data in PostgreSQL.
3. Builds dashboard data and churn model features.
4. Estimates monthly service prices from the source data.
5. Creates train, validation, and test datasets.
6. Tunes and compares churn models.
7. Tracks model runs and versions in MLflow.
8. Runs batch predictions and records their history.

Customers with no known churn result are not used to train the model. They can
still receive predictions.

## Project layout

```text
data/customer_raw/              Source Excel files
data/processed/                 Generated tables, splits, and price estimates
data/TelecomTS/                 Network time-series data
documentation/                  Project notes and architecture diagrams
  ERD_BSS.drawio                Database entity relationship diagram
  System architecture diagram.pdf
backend/                        FastAPI application and backend dependencies
frontend/                       React/Vite application
docker-compose.yml              Local application, databases, tools and MLflow
etl/
  shared/
    db.py                       Database connections and setup helpers
    load.py                     Generic insert/upsert helpers
    issues.py                   Data quality issue collection
    config.py                   Project paths shared by all domains
  customers/
    pipeline.py                 Read, clean, and normalize source files
    analytics.py                Build customer analytics and churn features
    load.py                     Load core tables and process change events
    run.py                      Run customer ETL commands
    config.py                   Source columns, products, prices, and features
  network/
    config.py                   Network parquet contract and dataset constants
    pipeline.py                 Read/validate parquet/splits, build metadata frames
    load.py                     Upsert network metadata tables
    run.py                      Run network metadata ETL commands
    README.md                   Network ETL overview
ml/
  shared/
    feature_hash.py             Hash features to detect changed inputs
    sync_registry.py            Sync model versions with PostgreSQL
    mlflow.py                   MLflow tracking URI and alias helpers
  customers/
    README.md                   Plain-language customer ML overview
    split.py                    Create customer train, validation, and test data
    train.py                    Tune, compare, and train churn models
    batch_predict.py            Create customer churn predictions
    promote.py                  Promote a model to champion
    config.py                   Shared churn model settings
  network/
    README.md                   Plain-language network ML overview
    config.py                   Shared network model settings and feature contract
    build_dataset.py            Build the TelecomTS window feature table
    split.py                    Write/verify file-grouped TelecomTS splits
    cv.py                       Grouped CV folds and leakage checks
    train.py                    Tune, train, and register the anomaly model
    evaluate_test.py            One-off test evaluation report
    promote.py                  Promote a model to champion
    batch_predict.py            Score parquet features into prediction tables
sql/
  01_schema.sql                 Create database schemas and tables
  02_seed.sql                   Add lookup data and product prices
  03_checks.sql                 Check loaded data
  04_prediction_jobs.sql        Add prediction jobs to existing databases
  05_prediction_job_model_version.sql  Add optional job model version
notebooks/customers/
  01_raw_eda.ipynb              Explore the source data
  02_pricing_regression.ipynb   Estimate monthly service prices
  03_ml_eda.ipynb               Explore model features
  04_model_training.ipynb       Tune models and compare ROC/PR curves
notebooks/network/
  01_eda_network.ipynb          Explore local TelecomTS windows and parquet features
  02_ml_eda.ipynb               Explore the grouped train split
  03_model_training.ipynb       Inspect grouped CV, threshold, and validation errors
```

## Run the application

The commands below use a POSIX shell and run from the repository root. Install
Docker Engine with the Compose plugin, Python, and Node.js 22 (the version used
by the frontend Dockerfile). PostgreSQL uses port 5432, MLflow 5000, FastAPI
8000, and the frontend 5173.

Create a local `.env` if you do not already have one:

```bash
cp .env.example .env
```

Set `DATABASE_URL` to the main PostgreSQL database on `localhost:5432`, using
the same user, password, and database as Compose. Compose reads
`MAIN_POSTGRES_USER`, `MAIN_POSTGRES_PASSWORD`, and `MAIN_POSTGRES_DB` (defaults:
`postgres`, `postgres`, and `telecom_intelligence`). The similarly named
`POSTGRES_*` variables in `.env.example` do not configure this Compose service.
Set `MLFLOW_TRACKING_URI=http://localhost:5000/mlflow` for local Python processes and
include `http://localhost:5173` in `CORS_ORIGINS`. Never commit `.env`.
Existing PostgreSQL volumes retain their original credentials when environment
variables change.

### Full stack in Docker

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

Open the frontend at http://localhost:5173, API documentation at
http://localhost:8000/docs, and MLflow at http://localhost:5000/mlflow/. The frontend
image serves a build through nginx; rebuild it after frontend code changes.
Similarly, rebuild the backend image after backend changes:

```bash
docker compose up -d --build backend frontend
```

See the [backend README](backend/README.md) for prediction jobs and the schema
updates required for existing PostgreSQL volumes or databases initialized by ETL.

Stop the stack with `docker compose down`. Named database and MLflow artifact
volumes remain available for the next start. Initial SQL scripts run when a new
PostgreSQL data volume is initialized; restarting does not reload data or rerun
the scripts.

### Local backend and frontend with reload

Start the databases, MLflow, and prediction worker/dispatcher in Docker. Stop the
containerized frontend and backend first if they are running, to free ports:

```bash
docker compose stop frontend backend
docker compose up -d postgres mlflow-db mlflow tools prediction-worker prediction-dispatcher
```

In one terminal, install backend dependencies and run FastAPI with reload:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements/requirements-local.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal, start the Vite development server:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Vite reloads frontend changes and proxies `/api`
and `/health` to `http://localhost:8000` by default. API docs are at
http://localhost:8000/docs. The Docker frontend's nginx proxy targets the
Docker service named `backend`, so use Vite when FastAPI runs on the host.
Stop each local server with Ctrl+C; run `docker compose down` from the project
root to stop the containers.

### Load customer data locally

Run these commands in PowerShell after configuring `.env` as described above.
The root requirements file installs the ETL and ML dependencies.

```powershell
pip install -r requirements.txt
# Create the database and tables.
python -m etl.customers.run --create-db --init-db

# Load the source data.
python -m etl.customers.run --full

# Check the loaded data.
psql -U postgres -d telecom_intelligence -f sql/03_checks.sql
```

You can test the data cleaning step without a database:

```powershell
python -m etl.customers.run --dry-run
```

The dry run writes cleaned files to `data/processed/`.
It does not connect to PostgreSQL. It writes CSV previews of the core tables,
customer analytics, churn features, ETL issues, and a summary file.

### Incremental ETL

The source files are a static snapshot. The project can simulate a later
customer change:

```powershell
python -m etl.customers.run --simulate-change <customer_id>
python -m etl.customers.run --incremental
```

The first command adds a pending row to `core.data_change_log`. The second
updates analytics and churn features only for affected customers. In a live
application, the customer update and its change-log row should be saved in the
same database transaction.

Data changes do not retrain the model. Model training is a separate step.

## Data in the database

| Area | What it stores |
|---|---|
| `staging` | Import batches and data quality issues |
| `core` | Clean customer, service, and billing data |
| `analytics` | Customer reports and churn model features |
| `ml` | Model versions, predictions, and prediction runs |

`staging` keeps ETL batch records and data-quality issues. Raw Excel rows are
not stored there.

`analytics.customer_churn_features` contains the model inputs and
`target_churn`. The target is `1` for customers who left and `0` for customers
who stayed or joined. It is `NULL` when the outcome is not known.

### Core tables

- `core.locations`: ZIP code, city, state, country, and coordinates.
- `core.customers`: customer profile, contract, payment method, internet type,
  unlimited data, and referrals.
- `core.contract_types` and `core.payment_methods`: lookup values used by
  customers.
- `core.product_catalog`: products and their estimated monthly prices.
- `core.service_instances`: products used by each customer. Its
  `monthly_price` is a copy of the catalog price at load time.
- `core.customer_billing`: charges, refunds, revenue, and
  `monthly_adjustments`, `avg_mothly_long_dist`, and `avg_monthly_GB`.
- `core.status`: customer status, satisfaction, churn reason and category,
  and CLTV.
- `core.data_change_log`: customer changes waiting for incremental ETL.

`analytics.customer_analytics` has one wide row per customer for reports.
`analytics.customer_churn_features` has the features used for training and
batch scoring. Some source fields are kept for analysis but are not model
inputs.

## Product price estimates

The source files do not include an official price list. The notebook
`notebooks/customers/02_pricing_regression.ipynb` estimates a monthly price for
each service:

1. It joins customer and service data.
2. It uses service flags and internet type to explain the customer's monthly
   charge.
3. It fits a linear regression and treats the coefficients as estimated
   service prices.
4. It rounds the results and saves them to
   `data/processed/pricing_coefficients.json`.

The reviewed prices are also listed in `etl/customers/config.py` and `sql/02_seed.sql`.
ETL uses these values to seed `core.product_catalog` and to create each
customer's service instances. `monthly_adjustments` is the monthly charge minus
the estimated prices of active services. It can include discounts and
estimation error.

In the current notebook run, R-squared is about 0.993 and the mean absolute
error is about $1.13. These numbers describe how well the regression matches
this dataset. The estimates are not official prices.

## Train the churn models

Create the data splits, then run training:

```powershell
python -m ml.customers.split
python -m ml.customers.train
```

`ml.customers.split` reads `analytics.customer_churn_features` and creates stratified
70/15/15 train, validation, and test files in `data/processed/splits/`.
Customers with a `NULL` churn target are left out of supervised training.

Training compares four models:

- Logistic Regression
- Support Vector Machine (SVM)
- Random Forest
- HistGradientBoosting

For each model, the search tests 10 parameter settings with 3-fold
cross-validation. It scores each setting by ROC-AUC and Average Precision (AP),
which summarizes the precision-recall curve. The best setting is chosen by
cross-validation ROC-AUC. The final model is chosen by validation ROC-AUC. AP
is reported alongside ROC-AUC. Precision, recall, and F1 at a 0.5 score are
extra information; they do not choose the model.

Imputation, scaling, and one-hot encoding are part of each model pipeline.
Cross-validation fits these steps using only that fold's training rows.

The test data is kept separate until the final evaluation. This gives a fairer
check of how the selected model may work on new customers. The search is a
small, repeatable test of settings. It may improve results, but it does not
guarantee the best possible model.

Training saves the model and details in `ml/artifacts/`, including a versioned
copy and metadata. If MLflow is available, the run stores parameters, CV
scores, validation scores, test scores, and the selected model. If the
application database is available, its ML tables are also updated.

The `champion` is the model used for batch predictions. A `candidate` is a new
model waiting for review. The first model becomes champion if none exists.
Later models become candidates until they are promoted.

## Open MLflow

Start the MLflow server:

```powershell
docker compose up -d mlflow
```

Open [http://localhost:5000/mlflow/](http://localhost:5000/mlflow/). The default
`MLFLOW_TRACKING_URI` in `.env.example` points to this address.

Docker starts the MLflow server and a separate PostgreSQL database for MLflow
runs and registry metadata. Model files are stored in a Docker volume. This
database is separate from the application database set by `DATABASE_URL` in
`.env`. The application database also keeps a mirror of model versions for
batch prediction. MLflow runs represent training runs; customer and network
prediction runs are recorded in the application PostgreSQL database, not as
MLflow runs. The API worker loads local artifacts; a CLI prediction can request
MLflow with `--from-mlflow` and falls back to local artifacts on load failure.

To stop the server:

```powershell
docker compose down
```

## Use or promote a model

Run batch predictions using the current champion:

```powershell
python -m ml.customers.batch_predict
```

Review a candidate before making it the champion. Replace the example value
with its model version ID:

```powershell
python -m ml.customers.promote --version churn_model-20261210120000-abcdef
```

### Batch prediction behavior

Batch prediction uses the champion and local versioned model artifact by
default. Add `--from-mlflow` to load the champion from the MLflow Registry.
For each customer, the job compares the model version and a hash of the model
features with the latest successful prediction. If neither changed, it skips
the customer unless `--force` is used.

The job keeps current predictions as well as prediction history. Failed
customers are recorded with their run, so they can be retried later:

```powershell
python -m ml.customers.batch_predict --retry-run <run_uuid>
```

By default, the job is marked as started by a CSR (`--triggered-by csr`).
Customer changes and model promotion do not start prediction jobs
automatically; a CSR or another caller starts them.

## Important model notes

The final model uses 27 of the 29 candidate features. `total_revenue` and
`avg_mothly_long_dist` remain in the feature table and split files so EDA can
be repeated, but they are excluded from model training and feature hashes.

These fields are deliberately not model inputs:

- `churn_label` and `churn_value`: they are target values.
- `churn_score`: its source and calculation time are not confirmed.
- `churn_category`, `churn_reason`, and `status`: they reveal or describe the
  outcome.
- `CLTV`: its source and calculation time are not confirmed.
- `satisfaction_score`: use it only if it is known at prediction time.

`ml.customers.split` creates the stratified train/validation/test files. During model
training, each pipeline fits imputation, encoding, and scaling using only its
training fold. 

## Network analytics data

`data/TelecomTS/` contains the local network time-series data used for
exploring network KPIs and unusual patterns: 33 `chunked.jsonl` files across 11
scenarios. The EDA notebook reads these local files and
`data/network/telecomts_chunks.parquet`; it does not download from HuggingFace.

`ml/network/build_dataset.py` converts the 128-point raw windows into
`data/network/telecomts_chunks.parquet` (32,000 rows × 204 columns: 17
metadata/target columns and 187 numeric features). `ml/network/split.py`
writes file-grouped `data/network/splits/{train,validation,test}.parquet`.

Features, labels, and splits stay in parquet. PostgreSQL stores network
metadata (`network.datasets`, `network.source_files`, `network.fragments`), the
prediction layer (`network.fragment_predictions`,
`network.fragment_prediction_history`, `network.prediction_runs`,
`network.prediction_run_items`), and the shared `ml.models` /
`ml.model_versions` registry. The five legacy feature, label, and KPI dictionary
tables are not part of the design. See [Network ETL](etl/network/README.md),
[Network ML](ml/network/README.md), and the diagram in
`documentation/Network_ERD.drawio`.

```powershell
# Validate parquet/splits and write dry-run previews (no database)
python -m etl.network.run --dry-run

# Load network metadata into PostgreSQL
python -m etl.network.run --create-db --init-db --full

# Train the anomaly model (train/validation only), audit test separately
python -m ml.network.train
python -m ml.network.evaluate_test --version <model_version_id>
python -m ml.network.promote --version <model_version_id>

# Batch prediction from parquet features
python -m ml.network.batch_predict
```

The metadata loader validates the 204-column parquet contract, window timing,
labels/duration/affected-KPI consistency, and split coverage before writing;
critical issues block the load. `ml.network.train` uses whole-file grouped
cross-validation, selects by validation PR-AUC, and picks the threshold on
validation (max recall at FPR <= 0.01 with max-F1 fallback).
