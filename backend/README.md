# Telecom Intelligence API

FastAPI provides the API used by the dashboard. Prediction jobs run in a separate Celery worker using the existing customer churn and network anomaly pipelines.

## Stack

- FastAPI and Uvicorn for HTTP routes, with Pydantic for request and response schemas.
- SQLAlchemy and psycopg2 for PostgreSQL queries. PostgreSQL stores jobs, run
  details, and predictions.
- Celery runs the prediction pipelines in a separate worker. Redis carries
  queued messages from the dispatcher to the worker.
- MLflow tracks experiments and model versions. The API-triggered worker
  currently loads model artifacts from the mounted repository.
- Docker Compose runs the API, frontend, dispatcher, worker, and their dependencies.

## Run the stack

Run from the repository root.

```sh
docker compose up -d --build
docker compose ps
```

Open the frontend at http://localhost:5173 and Swagger at http://localhost:8000/docs.
For a PostgreSQL volume created before prediction jobs were added, apply the
additive schema updates once. New Compose volumes apply all scripts during
initialization. The ETL `--init-db` command applies only `01_schema.sql` and
`02_seed.sql`; databases initialized that way also need both updates below.

```sh
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/04_prediction_jobs.sql
```

Apply the model version update once on existing databases before starting the API and worker with this code.

```sh
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/05_prediction_job_model_version.sql
```

For local reload, stop the Docker frontend and API, then keep the databases, MLflow and prediction services running in Docker.

```sh
docker compose stop frontend backend
docker compose up -d --build prediction-worker prediction-dispatcher
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements/requirements-local.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The root `.env` should point `DATABASE_URL` at the main PostgreSQL instance on `localhost:5432`. In another terminal, run `cd frontend && npm ci && npm run dev`. Vite proxies `/api` to the local FastAPI server.

The worker needs the model artifacts in the mounted repository and scoring inputs for the requested domain. Customer scoring uses the churn features in PostgreSQL. Network scoring uses `data/network/telecomts_chunks.parquet` and the corresponding fragment records. Prepare data and train the models using the commands in the [root README](../README.md).

## Prediction API

| Method and path | Purpose |
|---|---|
| `GET /api/v1/customers` | Browse customers; supports contract, tenure, risk, and churn-probability filters plus sorting by those fields. |
| `POST /api/v1/customers/prediction-jobs` | Queue churn predictions for one customer or all customers. |
| `POST /api/v1/network/prediction-jobs` | Queue anomaly predictions for one fragment or all fragments. |
| `GET /api/v1/prediction-jobs/{job_id}` | Retrieve status and progress for either domain. |
| `GET /api/v1/models` | List registered models, versions, aliases, and available validation metrics. |
| `GET /api/v1/models/{model_id}` | Show one model with its versions and validation metrics. |
| `PUT /api/v1/models/{model_id}/champion` | Promote a model version to Champion. |
| `GET /api/v1/prediction-runs?domain=customers` | Browse runs; filter by `status` or `model_version_id`, and sort by start time, model version, status, or outcome counts. Use `domain=network` for network runs. |

See [Swagger UI](http://localhost:8000/docs) for request examples and response schemas.

Both prediction POST routes accept an optional `model_version_id`. An explicit
version must belong to the prediction domain. The worker uses its artifact for
that job. Omit the field to use the Champion. A job fails if no Champion exists.
The selected version can replace the current
prediction for the scored inputs while preserving their prediction history.

Metrics come from versioned JSON training reports under `ml/artifacts`.
Docker mounts the directory read-only for the API. Registry versions without
a training report have no validation metrics in the response.

Use **Promote to Champion** on the model details page to change the Champion.
Promotion coordinates PostgreSQL and MLflow aliases when an MLflow version is
available; see the promotion code for rollback behavior. The worker needs the
selected version's local artifacts to score inputs.

## Network API

| Method and path | Purpose |
|---|---|
| `GET /api/v1/network/summary` | Show network dataset, file, fragment, and anomaly counts. |
| `GET /api/v1/network/source-files` | List imported source files and their available time ranges. |
| `GET /api/v1/network/fragment-series?fragment_id=...&kpi=...` | Read one numeric KPI series for a fragment. |
| `GET /api/v1/network/fragments` | Browse fragments and their latest predictions. |
| `GET /api/v1/network/fragments/{fragment_id}` | Show fragment details, source file, and prediction history. |
| `GET /api/v1/network/fragment-series/all?fragment_id=...` | Read all numeric KPI series for one window in a single source-file pass. |
| `GET /api/v1/network/prediction-runs` | Browse network prediction runs. |
| `GET /api/v1/network/prediction-runs/{run_id}` | Show one run and its per-fragment outcomes. |

## Prediction job lifecycle

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as FastAPI
    participant DB as PostgreSQL
    participant D as Dispatcher
    participant R as Redis
    participant W as Celery worker

    UI->>API: POST prediction job
    API->>DB: Insert queued job
    API-->>UI: 202 + job_id
    D->>DB: Find eligible jobs
    D->>R: Publish job_id
    R->>W: Deliver task
    W->>DB: Mark running and save run and predictions
    loop Every 3 seconds while queued or running
        UI->>API: GET job status
        API->>DB: Read job and count run items
        API-->>UI: Status and progress
    end
    W->>DB: Save final status
```

1. **Accept.** FastAPI validates the requested scope, inserts a `queued` row
   into `ml.prediction_jobs`, commits it, and returns the job ID.
2. **Dispatch.** The dispatcher checks PostgreSQL for eligible jobs every
   two seconds and publishes their IDs to Redis for Celery.
3. **Run.** The worker claims the job, switches it to `running`, and calls the
   customer or network batch pipeline. When the pipeline creates a run,
   it uses the job ID as the run ID. It writes predictions and per-item
   outcomes to the existing tables in `ml` or `network`.
4. **Report.** FastAPI reads the job status and counts saved run items for
   progress. The worker copies the final run status to the job. If the
   pipeline fails before creating a run, the job can still report `failed`.
   The dashboard reads these updates through the shared status route. FastAPI
   uses the job's stored domain to find the matching run and its items.

Prediction jobs and per-item outcomes are stored in PostgreSQL; API-triggered
or CLI inference does not create an MLflow tracking run. MLflow tracks training
runs and registered model versions. A job that fails before a prediction run is
created is visible in `ml.prediction_jobs` but has no prediction-run row.

### Job statuses

| Status | Meaning |
|---|---|
| `queued` | The job is saved and waiting for a worker. |
| `running` | A worker has claimed the job. |
| `success` | The run finished without failed items. Some items may have been skipped because an existing prediction was reused. |
| `partial` | Some items failed and at least one was processed or skipped. |
| `failed` | The job could not run, was interrupted, or all processed items failed. |

`success`, `partial`, and `failed` are terminal statuses. Progress counts
processed, skipped, and failed items together.

### Prediction data relationships

This diagram shows the job-related subset of the schema. The dashed links
from jobs to runs represent an application-level match: for API jobs,
`job_id` equals `run_id` after a run is created. They are not foreign keys,
and jobs that fail before run creation have no matching run.

```mermaid
erDiagram
    ML_PREDICTION_JOBS {
        uuid job_id PK
        text domain
        text target_id
        boolean force
        text status
        text error
        timestamptz created_at
        timestamptz dispatch_after
    }
    ML_PREDICTION_RUNS {
        uuid run_id PK
        varchar model_version_id FK
        varchar status
        int total_customers
    }
    NETWORK_PREDICTION_RUNS {
        uuid run_id PK
        varchar model_version_id FK
        varchar status
        int total_fragments
    }
    ML_MODEL_VERSIONS {
        varchar model_version_id PK
        varchar model_id FK
    }
    ML_PREDICTION_RUN_ITEMS {
        uuid run_id PK,FK
        varchar customer_id PK
        varchar status
    }
    NETWORK_PREDICTION_RUN_ITEMS {
        uuid run_id PK,FK
        varchar fragment_id PK,FK
        varchar status
    }
    NETWORK_FRAGMENT_PREDICTION_HISTORY {
        bigint prediction_id PK
        uuid run_id FK
        varchar fragment_id FK
        varchar model_version_id FK
    }
    ML_PREDICTION_JOBS o|..o| ML_PREDICTION_RUNS : "job_id = run_id"
    ML_PREDICTION_JOBS o|..o| NETWORK_PREDICTION_RUNS : "job_id = run_id"
    ML_MODEL_VERSIONS ||--o{ ML_PREDICTION_RUNS : uses
    ML_MODEL_VERSIONS ||--o{ NETWORK_PREDICTION_RUNS : uses
    ML_PREDICTION_RUNS ||--o{ ML_PREDICTION_RUN_ITEMS : contains
    NETWORK_PREDICTION_RUNS ||--o{ NETWORK_PREDICTION_RUN_ITEMS : contains
    NETWORK_PREDICTION_RUNS ||--o{ NETWORK_FRAGMENT_PREDICTION_HISTORY : records
```

## Delivery and recovery

PostgreSQL holds pending jobs and status. The dispatcher sends due jobs to Redis from that table, so submission remains durable even if Redis is temporarily unavailable. The dispatcher republishes uncompleted jobs after five minutes when no worker holds their job lock. Celery can deliver the same message more than once. The worker uses a PostgreSQL advisory lock and the job ID as the run ID to prevent concurrent duplicate execution and recover a completed run after a crash.

If execution is interrupted after starting a run, the worker marks it failed on recovery and keeps committed results. Submit a new job to continue. At execution time the pipelines choose the explicit version or the Champion.

Inspect delivery and execution with `docker compose logs -f prediction-dispatcher prediction-worker`. The current API has no authentication. Keep prediction triggers on the local or trusted development network until access control is added.
