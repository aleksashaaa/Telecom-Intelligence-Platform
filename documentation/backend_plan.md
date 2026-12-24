# Backend — план разработки

Статус: **каркас поднят (`backend/main.py` + `backend/Dockerfile` в `docker-compose.yml`), далее — подключение БД и API v1**.

## 1. Что уже сделано

- В `docker-compose.yml` поднят сервис `backend` (порт `8000`, healthcheck `GET /health`).
- Созданы `backend/__init__.py`, `backend/main.py`, `backend/Dockerfile`.
- `backend/main.py` запускает FastAPI (`create_app()`), настраивает `CORSMiddleware` из `CORS_ORIGINS` и отдаёт `GET /health` (`{"status": "ok"}`), который уже используют `docker-compose.yml` и `frontend/nginx.conf`.
- В `sql/01_schema.sql` и `sql/02_seed.sql` уже реализованы все таблицы **обеих** подсистем:
  - Customer: `core.*`, `analytics.*`, `staging.*`, `ml.*`
  - Network: `network.datasets`, `network.source_files`, `network.fragments`, `network.fragment_predictions`, `network.fragment_prediction_history`, `network.prediction_runs`, `network.prediction_run_items`
- ETL и ML-пайплайны (`etl.customers`, `ml.customers`, `etl.network`, `ml.network`) уже работают в контейнере `tools`, пишут данные в PostgreSQL и регистрируют модели (`telco_churn`, `network_anomaly`) в MLflow.

## 2. Цели и ограничения

- Отдавать frontend/CSR-интерфейсу данные из существующих таблиц PostgreSQL:
  - клиенты, аналитика, churn-прогнозы и история прогнозов;
  - сетевые фрагменты, anomaly-прогнозы и история/запуски;
  - модели (`churn_model`, `network_anomaly`) и версии из `ml.model_versions`;
  - батчи ETL (`staging.import_batches`) и data quality issues (`staging.etl_issues`).
- На текущем этапе API **read-only**: ETL и ML запускаются через CLI в `tools` (`docker compose exec -T tools python -m ...`). Запуск пересчётов через API — отдельный следующий этап.
- Источник истины схемы БД — `sql/01_schema.sql` + `sql/02_seed.sql`. Не использовать `Base.metadata.create_all()` и не вводить Alembic на этом этапе.
- Стек: **FastAPI + Pydantic v2 + SQLAlchemy 2 (sync) + psycopg2**.
- `backend` не импортирует `etl.*` и `ml.*`.
- Аутентификация, авторизация и RBAC в план не входят.

## 3. Структура папок

```text
backend/
  __init__.py
  Dockerfile                    # уже есть; добавить sqlalchemy>=2.0, psycopg2-binary
  main.py                       # уже есть; подключает app/routers и сохраняет GET /health
  app/
    __init__.py
    core/
      __init__.py
      config.py                 # env: DATABASE_URL, APP_ENV, CORS_ORIGINS, LOG_LEVEL
      logging.py                # request id, метод/путь/статус/время (без секретов и ПДн)
    db/
      __init__.py
      session.py                # engine, SessionLocal, get_db()
      models/
        __init__.py
        base.py                 # DeclarativeBase
        core.py                 # customers, status, billing, services, product_catalog
        analytics.py            # customer_analytics, customer_churn_features
        ml.py                   # models, model_versions, churn_predictions, history, runs
        network.py              # datasets, source_files, fragments, fragment_predictions, runs
      repositories/
        __init__.py
        customers.py
        analytics.py
        predictions.py
        etl.py
        network.py
    schemas/
      __init__.py
      common.py                 # Page[T], ErrorResponse, HealthResponse
      customers.py
      analytics.py
      predictions.py
      etl.py
      network.py
    services/
      __init__.py
      customers.py
      dashboard.py
      predictions.py
      etl.py
      network.py
    api/
      __init__.py
      dependencies.py           # get_db, общие query-параметры пагинации
      errors.py                 # AppError -> JSON {detail, code}
      v1/
        __init__.py
        router.py               # агрегирует v1 роутеры, prefix="/api/v1"
        health.py               # /health (текущий), /health/live, /health/ready
        customers.py
        dashboard.py
        predictions.py
        etl.py
        network.py
```

Правило зависимостей:

```text
api -> services -> repositories -> db/models
api -> schemas
```

- `services` не знают про FastAPI `Request`/`Response`.
- `repositories` содержат только SQLAlchemy-запросы (`select(...)`, `func.count()`, явные join).

## 4. Конфигурация и Docker

В `backend/Dockerfile` при добавлении слоя БД доустановить:
- `sqlalchemy>=2.0`
- `psycopg2-binary`
- `pydantic>=2` (входит в `fastapi`, но явно зафиксировать при необходимости)

`DATABASE_URL` и `CORS_ORIGINS` уже передаются в сервис `backend` через `docker-compose.yml`:
- `DATABASE_URL=postgresql+psycopg2://postgres:postgres@postgres:5432/telecom_intelligence`
- `CORS_ORIGINS=http://localhost:5173`

Entrypoint сохраняется как `uvicorn backend.main:app --host 0.0.0.0 --port 8000` (совместимо с `backend/Dockerfile` и `docker-compose.yml`).

OpenAPI/Swagger: `http://localhost:8000/docs`.

## 5. Слой БД

`backend/app/db/session.py`:
- `engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)`
- `SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)`
- `get_db()` — FastAPI dependency, закрывает сессию в `finally`.

ORM-модели маппятся на существующие таблицы (`__table_args__ = {"schema": "..."}`).
Широкую `analytics.customer_churn_features` на старте достаточно маппить ключевыми полями (`customer_id`, `target_churn`, `feature_schema_version`, `feature_hash`, `updated_at`), а для `network.fragments` отдавать метаданные (`fragment_id`, `source_file_id`, `label`, `anomaly_type`, `affected_kpi`, `duration_s`, `num_samples` и т.д.) без лишнего дублирования сырых фич.

## 6. API v1

Все бизнес-роуты под `/api/v1`. Единый формат ошибок:

```json
{ "detail": "Customer not found", "code": "not_found" }
```

### Health

- `GET /health` — уже работает (`{"status": "ok"}`, нужен для `docker-compose` и `nginx`).
- `GET /health/live` — процесс жив.
- `GET /health/ready` — `SELECT 1` к PostgreSQL; `503`, если БД недоступна.

### Dashboard

- `GET /api/v1/dashboard/summary`
  - Customer: всего клиентов, распределения по `status`, `risk_level`, `contract_type`, последний run `ml.prediction_runs`, последний ETL batch;
  - Network: всего фрагментов, количество аномалий (`is_anomaly = true`), последний run `network.prediction_runs`.
- `GET /api/v1/dashboard/churn-risk` — агрегаты по `risk_level` и `contract_type`.

### Customers

- `GET /api/v1/customers`
  - пагинация: `limit` (по умолчанию 50, макс. 200), `offset`;
  - фильтры: `status`, `contract_type`, `risk_level`, поиск по `customer_id`;
  - ответ: `{items, total, limit, offset}`.
- `GET /api/v1/customers/{customer_id}`
  - профиль клиента, локация, услуги, billing, статус, аналитика, текущий churn-прогноз; `404` если нет.
- `GET /api/v1/customers/{customer_id}/predictions`
  - история прогнозов (`ml.churn_prediction_history`, `predicted_at DESC`), пагинация.

### Models и Prediction Runs

- `GET /api/v1/models` — список моделей (`churn_model`, `network_anomaly`) с их активной `champion`-версией.
- `GET /api/v1/models/{model_id}` — метаданные из `ml.models` и версии из `ml.model_versions` (`alias`, `is_active`, `mlflow_version`, `mlflow_run_id`).
- `GET /api/v1/prediction-runs` — запуски `ml.prediction_runs` с пагинацией.
- `GET /api/v1/prediction-runs/{run_id}` — детали и ошибки `ml.prediction_run_items`.

### ETL / Data Quality

- `GET /api/v1/etl/batches` — `staging.import_batches` (пагинация).
- `GET /api/v1/etl/issues` — `staging.etl_issues` с фильтрами по `batch_id` и `issue_type`.

### Network (схема `network.*` уже есть в БД)

- `GET /api/v1/network/summary` — счётчики `datasets`, `source_files`, `fragments`, `is_anomaly`, разбивка по `split` (`train`/`validation`/`test`) и `anomaly_type`.
- `GET /api/v1/network/fragments` — список фрагментов с текущим прогнозом (`network.fragments` + `network.fragment_predictions`), фильтры: `split`, `is_anomaly`, `anomaly_type`, `source_file_id`, поиск по `fragment_id`, пагинация `{items, total, limit, offset}`.
- `GET /api/v1/network/fragments/{fragment_id}` — карточка фрагмента, метаданные файла и история прогнозов (`network.fragment_prediction_history`).
- `GET /api/v1/network/prediction-runs` — запуски `network.prediction_runs` с пагинацией.
- `GET /api/v1/network/prediction-runs/{run_id}` — детали и ошибки `network.prediction_run_items`.

## 7. Порядок дальнейших работ

1. ~~Создать `backend/main.py` с `/health`, `backend/Dockerfile` и подключить в `docker-compose.yml`.~~ **(Готово)**
2. Добавить `sqlalchemy` и `psycopg2-binary` в `backend/Dockerfile`, создать `app/core/config.py`, `app/core/logging.py`, `app/db/session.py`, `app/api/errors.py`, `/health/ready`.
3. Описать ORM-модели и repositories для `core.*`, `analytics.*`, `ml.*`.
4. Реализовать `dashboard` и `customers` (`GET /customers`, `/{id}`, `/{id}/predictions`).
5. Реализовать `models`, `prediction-runs` и `etl` (`batches`, `issues`).
6. Описать ORM-модели и repositories для `network.*` и реализовать `/api/v1/network/*`.
7. Проверить контракты через `/docs` и frontend в `docker compose`.
8. Следующий этап (по необходимости): write-эндпоинты (запуск batch prediction / promote / ETL из UI).
