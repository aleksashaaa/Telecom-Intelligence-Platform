# Customer Analytics / Churn — архитектура и разбор по файлам

Документ описывает клиентскую (customer) часть платформы: от трёх Excel-файлов IBM Telco
до ETL, аналитических таблиц, обучения churn-модели, реестра моделей и batch-предсказаний.

> Ссылки на строки актуальны для текущего состояния репозитория. Формат: `файл:строки`.
> Если файл будет меняться, номера строк нужно обновлять.

---

## 1. Общая архитектура

### 1.1 Слои

```mermaid
flowchart TD
    subgraph SOURCE["Источники"]
        XLS["data/customer_raw/*.xlsx<br/>customers / services / status"]
        NB["notebooks/customers/02_pricing_regression.ipynb<br/>оценка цен услуг"]
        SEED["sql/02_seed.sql<br/>справочники и product_catalog"]
    end

    subgraph ETL["ETL — etl/"]
        RAW["pipeline.py<br/>read_raw_files / build_core_frames"]
        DB["load.py<br/>upsert_df / insert_df / change log"]
        AN["analytics.py<br/>build_analytics / rebuild_analytics"]
        RUN["run.py<br/>--full / --incremental / --dry-run"]
    end

    subgraph PG["PostgreSQL"]
        STG["staging<br/>import_batches, etl_issues"]
        CORE["core<br/>customers, service_instances,<br/>customer_billing, status,<br/>data_change_log, ..."]
        ANA["analytics<br/>customer_analytics,<br/>customer_churn_features"]
        MLDB["ml<br/>models, model_versions,<br/>churn_predictions, history,<br/>prediction_runs, run_items"]
    end

    subgraph MLFLOW["ML-контур — ml/customers/"]
        SPLIT["split.py<br/>70/15/15 Parquet"]
        TRAIN["train.py<br/>CV, подбор, обучение,<br/>MLflow + PostgreSQL mirror"]
        REG["sync_registry.py + promote.py<br/>candidate / champion"]
        PRED["batch_predict.py<br/>batch scoring + feature-hash reuse"]
        HASH["feature_hash.py<br/>SHA-256 канонических признаков"]
        CFG["config.py<br/>константы, пороги риска"]
        ART["ml/artifacts/<br/>*.pkl, *.json, versions/"]
    end

    XLS --> RAW
    NB --> SEED
    SEED --> CORE
    RAW --> RUN
    RUN --> DB
    DB --> CORE
    DB --> STG
    CORE --> AN
    AN --> ANA
    ANA --> SPLIT
    SPLIT --> TRAIN
    TRAIN --> ART
    TRAIN --> MLFLOW
    TRAIN --> MLDB
    MLDB --> PRED
    ART --> PRED
    CFG --> SPLIT
    CFG --> TRAIN
    CFG --> PRED
    HASH --> AN
    HASH --> PRED
    PRED --> MLDB
    CORE -. "data_change_log" .-> RUN
```

### 1.2 Главная идея

1. **ETL** читает три Excel-файла, чистит и нормализует их в `core.*`.
2. **Analytics** собирает одну широкую строку на клиента (`analytics.customer_analytics`)
   и отдельную таблицу признаков для модели (`analytics.customer_churn_features`).
   Туда же пишутся `target_churn`, `feature_schema_version` и `feature_hash`.
3. **Split** делает стратифицированные `train/validation/test` Parquet-файлы
   (70/15/15), исключая клиентов с неизвестным исходом (`target_churn IS NULL`).
4. **Train** сравнивает 4 семейства моделей, подбирает гиперпараметры через
   `RandomizedSearchCV`, выбирает лучшую по validation ROC-AUC, переобучает на
   `train + validation`, один раз оценивает на `test`, сохраняет артефакты,
   логирует в MLflow и синхронизирует версию в PostgreSQL.
5. **Promote** переключает alias `champion` в PostgreSQL и MLflow.
6. **Batch predict** загружает champion-модель, для каждого клиента сравнивает
   `model_version_id + feature_hash + feature_schema_version` с последним
   успешным прогнозом и пересчитывает только изменившихся (или всех при `--force`).

### 1.3 Что где лежит

| Файл                                                           | Назначение                                                                                            |
| -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `etl/customers/config.py`                                                | константы customer ETL: исходные файлы/колонки, справочники, цены, список признаков                   |
| `etl/customers/pipeline.py`                                              | чтение Excel, очистка, сборка `CoreFrames`, проверки качества                                         |
| `etl/customers/analytics.py`                                             | сборка `customer_analytics` и `customer_churn_features`, feature hash, пересчёт `monthly_adjustments` |
| `etl/customers/load.py`                                                  | загрузка core-таблиц, батчи, change log, симуляция изменения клиента                                 |
| `etl/shared/load.py`                                                 | `insert_df` / `upsert_df` — общие батчевые вставки/upsert в PostgreSQL                               |
| `etl/customers/run.py`                                                   | CLI ETL: dry-run, full, incremental, init/create DB                                                   |
| `etl/shared/issues.py`                                                | сбор и агрегация Data Quality issues                                                                  |
| `etl/shared/db.py`                                                    | `DATABASE_URL`, engine, создание БД, выполнение SQL-файлов                                            |
| `sql/01_schema.sql`                                            | схемы `staging`, `core`, `analytics`, `ml`                                                            |
| `sql/02_seed.sql`                                              | справочники `contract_types`, `payment_methods`, `product_catalog`                                    |
| `sql/03_checks.sql`                                            | ручные проверки загруженных данных                                                                    |
| `ml/customers/config.py`                                       | константы ML: пути, имена, версии, пороги риска                                                       |
| `ml/shared/feature_hash.py`                                 | каноническое представление строки и SHA-256                                                           |
| `ml/customers/split.py`                                        | загрузка фич из БД/файла и split 70/15/15                                                             |
| `ml/customers/train.py`                                        | препроцессинг, кандидаты, CV-поиск, оценка, сохранение, MLflow/БД                                     |
| `ml/shared/sync_registry.py`                                | SQL-хелперы для `ml.models`, `ml.model_versions`, alias-логики                                        |
| `ml/customers/promote.py`                                      | перевод версии в `champion` с rollback alias в MLflow                                                 |
| `ml/customers/batch_predict.py`                                | batch-инференс, feature-hash reuse, история, retry                                                    |
| `notebooks/customers/01_raw_eda.ipynb`                         | EDA исходных данных                                                                                   |
| `notebooks/customers/02_pricing_regression.ipynb`              | OLS-оценка цен услуг                                                                                  |
| `notebooks/customers/03_ml_eda.ipynb`                          | EDA/отбор признаков                                                                                   |
| `notebooks/customers/04_model_training.ipynb`                  | исследование моделей и метрик                                                                         |
| `ml/artifacts/churn_model.pkl/.json`, `ml/artifacts/versions/` | локальные артефакты модели                                                                            |

---

## 2. Модель данных (PostgreSQL)

```mermaid
erDiagram
    CORE_LOCATIONS {
        varchar zip_code PK
        varchar country
        varchar state
        varchar city
        numeric latitude
        numeric longitude
    }
    CORE_CONTRACT_TYPES {
        smallint contract_type_id PK
        varchar name
    }
    CORE_PAYMENT_METHODS {
        smallint payment_method_id PK
        varchar name
    }
    CORE_CUSTOMERS {
        varchar customer_id PK
        varchar gender
        boolean senior_citizen
        boolean partner
        boolean dependents
        varchar zip_code FK
        integer tenure_months
        smallint contract_type_id FK
        boolean paperless_billing
        smallint payment_method_id FK
        integer referrals
        varchar internet_service_type
        boolean unlimited_data
    }
    CORE_PRODUCT_CATALOG {
        varchar product_id PK
        varchar name
        numeric price
        boolean is_active
    }
    CORE_SERVICE_INSTANCES {
        varchar service_instance_id PK
        varchar customer_id FK
        varchar product_id FK
        numeric monthly_price
        timestamptz started_at
        timestamptz ended_at
    }
    CORE_CUSTOMER_BILLING {
        varchar customer_id PK
        numeric monthly_charge
        numeric monthly_adjustments
        numeric total_charges
        numeric total_refunds
        numeric total_extra_data_charges
        numeric total_long_dist_charges
        numeric total_revenue
        numeric avg_mothly_long_dist
        numeric avg_monthly_GB
    }
    CORE_STATUS {
        varchar customer_id PK
        varchar status
        smallint satisfaction_score
        varchar churn_category
        varchar churn_reason
        numeric cltv
    }
    CORE_DATA_CHANGE_LOG {
        bigserial change_id PK
        varchar customer_id
        varchar change_type
        varchar status
        timestamptz changed_at
        timestamptz processed_at
        text etl_batch_id
    }
    ANALYTICS_CUSTOMER_ANALYTICS {
        varchar customer_id PK
        varchar status
        numeric cltv
        timestamptz updated_at
    }
    ANALYTICS_CUSTOMER_CHURN_FEATURES {
        varchar customer_id PK
        smallint target_churn
        varchar feature_schema_version
        char feature_hash
        timestamptz updated_at
    }
    ML_MODELS {
        varchar model_id PK
        varchar name
        varchar model_type
        varchar mlflow_model_name
    }
    ML_MODEL_VERSIONS {
        varchar model_version_id PK
        varchar model_id FK
        varchar mlflow_version
        varchar mlflow_run_id
        varchar feature_version
        varchar preprocessing_version
        jsonb feature_list
        varchar alias
        boolean is_active
        timestamptz activated_when
        timestamptz created_when
    }
    ML_CHURN_PREDICTIONS {
        varchar customer_id PK
        varchar model_version_id FK
        char feature_hash
        numeric churn_probability
        varchar risk_level
        varchar trigger_reason
        varchar feature_schema_version
        varchar preprocessing_version
        timestamptz predicted_at
    }
    ML_CHURN_PREDICTION_HISTORY {
        bigserial prediction_id PK
        varchar customer_id FK
        varchar model_version_id FK
        char feature_hash
        numeric churn_probability
        varchar risk_level
        varchar trigger_reason
        varchar feature_schema_version
        varchar preprocessing_version
        timestamptz predicted_at
    }
    ML_PREDICTION_RUNS {
        uuid run_id PK
        varchar model_version_id FK
        timestamptz started_at
        timestamptz finished_at
        varchar status
        integer total_customers
        integer processed
        integer skipped
        integer failed
        varchar triggered_by
        text notes
    }
    ML_PREDICTION_RUN_ITEMS {
        uuid run_id PK
        varchar customer_id PK
        varchar status
        varchar trigger_reason
        text error_message
        timestamptz processed_at
    }

    CORE_LOCATIONS ||--o{ CORE_CUSTOMERS : "zip_code"
    CORE_CONTRACT_TYPES ||--o{ CORE_CUSTOMERS : "contract_type_id"
    CORE_PAYMENT_METHODS ||--o{ CORE_CUSTOMERS : "payment_method_id"
    CORE_CUSTOMERS ||--o{ CORE_SERVICE_INSTANCES : "customer_id"
    CORE_PRODUCT_CATALOG ||--o{ CORE_SERVICE_INSTANCES : "product_id"
    CORE_CUSTOMERS ||--|| CORE_CUSTOMER_BILLING : "customer_id"
    CORE_CUSTOMERS ||--o| CORE_STATUS : "customer_id"
    CORE_CUSTOMERS ||--o{ CORE_DATA_CHANGE_LOG : "customer_id"
    CORE_CUSTOMERS ||--|| ANALYTICS_CUSTOMER_ANALYTICS : "customer_id"
    CORE_CUSTOMERS ||--|| ANALYTICS_CUSTOMER_CHURN_FEATURES : "customer_id"
    ML_MODELS ||--o{ ML_MODEL_VERSIONS : "model_id"
    ML_MODEL_VERSIONS ||--o{ ML_CHURN_PREDICTIONS : "model_version_id"
    ML_MODEL_VERSIONS ||--o{ ML_CHURN_PREDICTION_HISTORY : "model_version_id"
    CORE_CUSTOMERS ||--o{ ML_CHURN_PREDICTIONS : "customer_id"
    CORE_CUSTOMERS ||--o{ ML_CHURN_PREDICTION_HISTORY : "customer_id"
    ML_MODEL_VERSIONS ||--o{ ML_PREDICTION_RUNS : "model_version_id"
    ML_PREDICTION_RUNS ||--o{ ML_PREDICTION_RUN_ITEMS : "run_id"
```

### 2.1 Ключевые ограничения (`sql/01_schema.sql`)

- `analytics.customer_churn_features.target_churn` — nullable `SMALLINT CHECK (0,1)`
  (`sql/01_schema.sql:286-324`). `NULL` означает, что исход ещё не наблюдается.
- `ml.model_versions`:
  - `UNIQUE (model_id, mlflow_version)` — версия MLflow не дублируется (`:358`);
  - partial unique index `uq_model_versions_one_champion` — максимум один
    champion на модель (`:373-376`);
  - partial unique index `uq_model_versions_one_candidate` — максимум один
    candidate (`:378-381`);
  - `is_active` = `TRUE` только у PostgreSQL-champion (`:370-371`, обновляется в
    `sync_registry.set_alias`).
- `ml.churn_prediction_history` — `UNIQUE (customer_id, model_version_id, feature_hash)`
  (`:428-431`): повторный расчёт с теми же входами не создаёт дубль истории.
- `ml.churn_predictions` — одна актуальная строка на клиента (`customer_id PK`,
  `:388-404`), обновляется через upsert.
- `ml.prediction_run_items` — PK `(run_id, customer_id)` (`:458-467`), хранит
  статус `success/skipped/failed` по каждому клиенту запуска.
- `core.data_change_log` — outbox для инкрементального ETL со статусами
  `Pending/Processing/Processed/Failed` (`:196-214`).

---

## 3. ETL: исходные данные → core → analytics

### 3.1 Конфигурация (`etl/customers/config.py`)

- `RAW_FILES` — три исходных Excel-файла (`etl/customers/config.py:12-16`).
- `RAW_COLUMNS` — явный whitelist нормализованных колонок для каждого файла
  (`:21-49`). Если Excel содержит другое имя/набор колонок, `read_raw_files`
  упадёт с ошибкой.
- `CONTRACT_TYPES`, `PAYMENT_METHODS` — справочники (`:51-65`).
- `PRODUCT_CATALOG` / `PRODUCT_PRICE` — 12 продуктов и оценённые цены из
  pricing-ноутбука (`:68-83`).
- `SERVICE_INSTANCE_CODES` — маппинг продукта в код инстанса (`:85-98`).
- `FEATURE_SCHEMA_VERSION = "v2"` (`:100`).
- `MODEL_FEATURE_COLUMNS` — 29 кандидатов-признаков (`:106-117`).
- `FEATURE_COLUMNS_AFTER_EDA` — финальные 27 признаков (`:123-134`):
  исключены `total_revenue` и `avg_mothly_long_dist`.
- `FEATURE_TABLE_COLUMNS` — состав `analytics.customer_churn_features`
  (`:136-139`).

### 3.2 Чтение и очистка (`etl/customers/pipeline.py`)

```mermaid
flowchart LR
    A["3 Excel"] --> B["read_raw_files<br/>:169-187"]
    B --> C["normalize_columns<br/>:30-37"]
    C --> D["build_locations<br/>:218-256"]
    C --> E["build_customers<br/>:259-314"]
    C --> F["build_service_instances<br/>:317-384"]
    C --> G["build_billing<br/>:387-425"]
    C --> H["build_status<br/>:428-473"]
    D --> I["CoreFrames<br/>:194-215"]
    E --> I
    F --> I
    G --> I
    H --> I
    I --> J["build_core_frames<br/>:476-509"]
```

- `read_raw_files` (`etl/customers/pipeline.py:169-187`) читает все три файла как строки,
  нормализует имена колонок, переименовывает `customerid → customer_id`,
  `count → source_count` и проверяет точное совпадение с `RAW_COLUMNS`.
- `build_locations` (`:218-256`) дедуплицирует ZIP-коды, фиксирует конфликты
  локаций в `IssueCollector`.
- `build_customers`, `build_service_instances`, `build_billing`, `build_status`
  (`:259-473`) собирают нормализованные таблицы; конфликты между файлами
  (contract, tenure, internet, monthly/total charges) пишутся как
  `SOURCE_CONFLICT`.
- `build_core_frames` (`:476-509`) — оркестратор: merge customers + services
  (outer), строит справочники, продукт-каталог, сервисы, биллинг, статус,
  возвращает `CoreFrames` (dataclass, `:194-215`).
- `run_checks` (`:697`) запускает проверки ключей/констант, конфликтов,
  диапазонов и core-инвариантов.

### 3.3 Сборка аналитики (`etl/customers/analytics.py`)

`build_analytics` (`etl/customers/analytics.py:83-161`) получает core-фреймы и делает:

1. Merge `customers` с `locations`, `contract_types`, `payment_methods`,
   `billing`, `status` (`:93-102`).
2. Собирает множество продуктов на клиента из `service_instances` (`:104-108`)
   и булевы флаги услуг `has_*` (`:29-39`, `:110-113`).
3. `service_count`, `has_internet` (`:115-124`).
4. `target_churn` через `_target_churn` (`:69-80`):
   - `status == "Churned"` → `1`;
   - `Stayed` / `Joined` → `0`;
   - нет status-строки → `NULL` (`pd.NA`, `Int64`).
5. Числовые поля приводятся к numeric (`:127-133`), булевы заполняются `False`
   (`:135-139`), `updated_at = now(UTC)` (`:145`).
6. `customer_analytics` = срез `ANALYTICS_COLUMNS` (`:41-57`, `:147`).
7. `customer_churn_features` (`:149-156`):
   - все 29 кандидатов + `target_churn` + `feature_schema_version` + `updated_at`;
   - **feature hash считается только по 27 финальным признакам**
     `FEATURE_COLUMNS_AFTER_EDA` (`:153-155`), чтобы изменения в двух
     исключённых колонках не инвалидировали прогноз.

`rebuild_analytics` (`:264-298`):

- `recompute_monthly_adjustments` (`:242-261`) пересчитывает
  `monthly_adjustments = monthly_charge - SUM(service_instances.monthly_price)`
  для переданных `customer_ids` (или всех при `None`);
- `fetch_core_frames` (`:172-239`) читает core-таблицы (для incremental —
  с фильтром `WHERE customer_id = ANY(:ids)` для customers/services/billing/status);
- `build_analytics` → `upsert_df` в `analytics.customer_analytics` и
  `analytics.customer_churn_features` по `customer_id`.

`check_analytics` (`:301-331`) проверяет соответствие строк analytics ↔ features,
NULL в признаках (кроме `total_charges`, `target_churn`), валидность target,
формат SHA-256 hash.

### 3.4 Feature hash (`ml/shared/feature_hash.py`)

```mermaid
flowchart TD
    A["Строка features<br/>Mapping"] --> B["canonical_features<br/>:59-61<br/>сортировка колонок"]
    B --> C["_canonical_value<br/>:31-56"]
    C --> D["bool / int / float(round 6)<br/>NaN→None, Decimal→float<br/>Timestamp→isoformat<br/>pd.NA→None"]
    D --> E["serialize_features<br/>:64-70<br/>json.dumps sort_keys, compact, UTF-8"]
    E --> F["SHA-256 hex<br/>:73-75"]
    F --> G["add_feature_hash<br/>:78-84"]
```

Правила (`feature_hash.py:1-17`):

- участвуют только колонки модели;
- колонки сортируются по имени;
- значения нормализуются в JSON-примитивы;
- float округляется до 6 знаков, `NaN` → `null`;
- payload — компактный JSON без пробелов, UTF-8;
- результат — 64-символьный hex SHA-256;
- `feature_schema_version` и `preprocessing_version` хранятся рядом, **не внутри**
  хеша; версия схемы сравнивается отдельно в `batch_predict.trigger_for`.

### 3.5 Загрузка и CLI (`etl/customers/load.py`, `etl/shared/load.py`, `etl/customers/run.py`)

- `insert_df` / `upsert_df` (`etl/shared/load.py:43-89`) — батчевые вставки через
  `psycopg2.extras.execute_values`, `ON CONFLICT ... DO UPDATE`.
- `load_core` (`:137-158`) загружает справочники, customers, пересоздаёт
  `service_instances` для загруженных клиентов (DELETE + INSERT), затем billing/status.
- `create_batch` / `finish_batch` (`:100-130`) — аудит в `staging.import_batches`.
- `load_issues` (`:161-173`) — проблемы качества в `staging.etl_issues`.
- `record_initial_changes` (`:180-193`) — при full-load пишет по строке
  `INSERT/Processed` в `core.data_change_log` на каждого клиента (чтобы
  инкремент не обработал их повторно).
- `simulate_customer_change` (`:196-231`) — симуляция изменения:
  `tenure_months += 1`, `modified_when = now()` + `Pending` запись в change log.
- `fetch_pending_changes` (`:234-248`) — `SELECT ... WHERE status IN
('Pending','Failed') ORDER BY changed_at, change_id LIMIT ... FOR UPDATE SKIP LOCKED`.
- `mark_changes` (`:251-267`) — перевод статусов change log.

`etl/customers/run.py`:

- `build_everything` (`:116-132`): raw → core → checks → analytics → checks.
- `run_full` (`:181-227`):
  1. `build_everything`;
  2. отдельной транзакцией создаёт `staging.import_batches` (чтобы даже при
     падении можно было записать failed-статус);
  3. одной транзакцией: `load_core` → `load_issues` → `rebuild_analytics(None)`
     → `record_initial_changes` → `finish_batch`.
- `run_incremental` (`:230-297`):
  1. создаёт incremental batch;
  2. забирает pending/failed changes (лимит `--limit`, default 500) и помечает
     `Processing`;
  3. группирует изменения по `customer_id`;
  4. для каждого клиента в отдельной транзакции `rebuild_analytics(conn, [customer_id])`
     и `mark_changes(..., 'Processed')`;
  5. при ошибке клиента — `mark_changes(..., 'Failed', notes=...)`;
  6. итог: `success` / `partial` / `failed` по счётчикам.
- CLI (`:50-95`, `:300-336`):
  - `python -m etl.customers.run --dry-run` — без БД, CSV-превью в `data/processed/`;
  - `--create-db --init-db` — создать БД и выполнить `sql/01_schema.sql`,
    `sql/02_seed.sql`;
  - `--full` (или без явного действия) — полный ETL;
  - `--simulate-change [CUSTOMER_ID]` — записать изменение;
  - `--incremental` — обработать очередь изменений.

```mermaid
sequenceDiagram
    participant App as "Приложение / симулятор"
    participant CL as "core.data_change_log"
    participant ETL as "etl.customers.run --incremental"
    participant PG as "core + analytics"

    App->>CL: UPDATE core.customers + INSERT Pending
    ETL->>CL: SELECT Pending/Failed FOR UPDATE SKIP LOCKED
    ETL->>CL: mark Processing
    loop по каждому customer_id
        ETL->>PG: rebuild_analytics([customer_id])
        Note over PG: recompute monthly_adjustments,<br/>пересчёт customer_analytics +<br/>customer_churn_features + feature_hash
        ETL->>CL: mark Processed (или Failed)
    end
    ETL->>PG: finish import_batches (success/partial/failed)
```

> Важно: customer change **не запускает** обучение или batch prediction.
> Он обновляет только analytics/features (и `feature_hash`). Прогнозы
> пересчитываются отдельным запуском `ml.customers.batch_predict` (README:309-311).

---

## 4. Split (`ml/customers/split.py`)

- `KEEP_COLUMNS` (`split.py:30-36`): `customer_id`, все 29 `MODEL_FEATURE_COLUMNS`,
  `target_churn`, `feature_schema_version`, `feature_hash`.
- `load_features` (`:39-79`):
  - `--input` → parquet/CSV, иначе `SELECT * FROM analytics.customer_churn_features`;
  - проверяет наличие всех `KEEP_COLUMNS`;
  - `target_churn` приводится к numeric, строки с `NULL` **исключаются**
    (логируется количество);
  - если labeled-строк нет — `ValueError`;
  - target приводится к int и проверяется на `{0,1}`;
  - `feature_schema_version` заполняется `v2` при NULL.
- `split` (`:82-99`): два `train_test_split`:
  - первый: `test_size=0.30` → train 70% + remainder 30%;
  - второй: `test_size=0.50` от remainder → validation 15% + test 15%;
  - оба со `stratify=target`, `random_state=42`.
- `main` (`:111-130`): пишет `train.parquet`, `validation.parquet`,
  `test.parquet` в `--output-dir` (default `data/processed/splits`), логирует
  размеры и churn share.

Пример текущего артефакта (`ml/artifacts/churn_model.json`): train 4930,
validation 1056, test 1057 строк; 27 финальных признаков.

---

## 5. Обучение (`ml/customers/train.py`)

### 5.1 Поток

```mermaid
flowchart TD
    A["train.parquet<br/>validation.parquet<br/>test.parquet"] --> B["main :440-466<br/>feature_list = 27 финальных<br/>y = target_churn"]
    B --> C["tune_candidates :160-228"]
    C --> C1["для каждого из 4 кандидатов"]
    C1 --> C2["Pipeline(preprocess + model)<br/>StratifiedKFold(3)"]
    C2 --> C3["RandomizedSearchCV<br/>n_iter=10, n_jobs=-1<br/>scoring roc_auc + average_precision<br/>refit=roc_auc"]
    C3 --> C4["лучшие params → refit на всём train<br/>(SVC probability=True, RF n_jobs=-1)"]
    C4 --> D["evaluate :231-242 на validation<br/>+ confusion / metrics"]
    D --> E["best_name = max validation ROC-AUC<br/>:473-477"]
    E --> F["refit winner на train+validation<br/>:479-485"]
    F --> G["evaluate + confusion на test<br/>:484-487"]
    G --> H["version_id :489-492<br/>churn_model-YYYYMMDDHHMMSS-hex6"]
    H --> I["log_to_mlflow :250-344<br/>(если не --no-mlflow)"]
    H --> J["save joblib + metadata<br/>:510-548"]
    I --> K["sync_database :347-437<br/>PG mirror + alias<br/>(если не --no-db)"]
    J --> K
```

### 5.2 Препроцессинг и кандидаты

- `build_preprocessor` (`train.py:85-98`):
  - numeric: `SimpleImputer(strategy="median")` → `StandardScaler`;
  - categorical (`gender`, `contract_type`, `payment_method`, `internet_service_type`):
    `SimpleImputer(strategy="most_frequent")` → `OneHotEncoder(handle_unknown="ignore", sparse_output=False)`;
  - `ColumnTransformer`, `remainder="drop"`.
- `candidate_estimators` (`:101-129`):
  - `logistic_regression` — `LogisticRegression(max_iter=3000, random_state=42)`;
  - `support_vector_machine` — `SVC(C=1.0, kernel="rbf", probability=True, random_state=42)`;
  - `random_forest` — `RandomForestClassifier(n_estimators=300, max_features="sqrt",
min_samples_leaf=2, n_jobs=-1, random_state=42)`;
  - `hist_gradient_boosting` — `HistGradientBoostingClassifier(learning_rate=0.05,
max_iter=300, max_leaf_nodes=31, l2_regularization=1.0, random_state=42,
early_stopping=True, validation_fraction=0.1)`.
- `candidate_search_spaces` (`:132-157`) — сетки гиперпараметров по каждому
  кандидату.

### 5.3 Подбор (`tune_candidates`, `:160-228`)

- `StratifiedKFold(n_splits=3, shuffle=True, random_state=42)` (`:168-172`).
- Для каждого кандидата:
  - собирает `Pipeline(preprocess, model)` (`:180-182`);
  - SVC на время поиска получает `probability=False` (`:183-184`) — быстрее;
    RF — `n_jobs=1` (`:185-186`), чтобы не вкладывать параллелизм;
  - `RandomizedSearchCV(n_iter=10, scoring={"roc_auc", "average_precision"},
cv=3-fold, refit="roc_auc", n_jobs=-1, pre_dispatch="n_jobs",
error_score="raise")` (`:188-202`);
  - `search.fit(features, target)`;
  - клонирует пайплайн с `search.best_params_`, возвращает SVC `probability=True`,
    RF `n_jobs=-1`, дообучает на всём train (`:205-210`);
  - сохраняет `cv_metrics[name]` — ROC-AUC и AP лучшей конфигурации (`:213-218`).
- Возвращает `tuned`, `cv_metrics`, `best_params`.

### 5.4 Оценка и выбор

- `evaluate` (`:231-242`): `predict_proba[:,1]`; hard-label по порогу `0.5`;
  метрики `roc_auc`, `average_precision`, `log_loss`, `accuracy`, `precision`,
  `recall`, `f1`.
- `confusion` (`:245-247`): матрица ошибок по порогу `0.5`.
- Выбор победителя — **по validation ROC-AUC** (`:473-477`), не по CV и не по test.
- Финальный refit — на `concat(train, validation)` (`:479-483`), затем
  единственная оценка на `test` (`:484-487`).

### 5.5 Артефакты, MLflow, PostgreSQL mirror

- `version_id` — `churn_model-<UTC timestamp>-<6 hex>` (`:489-492`).
- `log_to_mlflow` (`:250-344`):
  - если `mlflow` не установлен — warning и `(None, None)`;
  - `set_tracking_uri(mlflow_tracking_uri())`, `set_experiment("telco_churn")`;
  - логирует params (алгоритм, версии, размеры, seed, search-настройки,
    выбранные гиперпараметры), CV/validation/test метрики, `feature_schema.json`,
    `tuning_results.json`;
  - `mlflow.sklearn.log_model(pipeline, artifact_path="model")`;
  - `mlflow.register_model(f"runs:/{run_id}/model", "telco_churn")`;
  - любые ошибки MLflow не валят обучение (warning, `(None, None)`).
- `sync_database` (`:347-437`):
  - если `DATABASE_URL` недоступен — warning, пропуск mirror;
  - в одной транзакции: `ensure_model` → `lock_model` (row lock на `ml.models`)
    → проверка существующей записи по `mlflow_version` (`get_registered_version`):
    - если та же `mlflow_run_id` — используется существующий `model_version_id`
      и alias (идемпотентный повтор синка);
    - если другой run — старая связь `mlflow_version` обнуляется;
  - alias: `champion`, если champion ещё нет, иначе `candidate`
    (`:400-404`);
  - `upsert_model_version` + `set_alias` + зеркалирование alias в MLflow через
    `set_mlflow_alias`;
  - при ошибке — попытка откатить MLflow alias; если не удалось — `RuntimeError`.
- `main` сохраняет:
  - `MODEL_PATH` (`ml/artifacts/churn_model.pkl`) и `METADATA_PATH` (`churn_model.json`);
  - версионированные копии в `ml/artifacts/versions/<version_id>.pkl/.json`
    (`:510-548`);
  - metadata содержит алгоритм, feature_list, версии, пороги риска, метрики CV/
    validation/test, confusion, лучшие params, пути артефактов (`:518-542`).
- Флаги CLI (`:440-449`): `--splits-dir`, `--output-dir`, `--database-url`,
  `--no-mlflow`, `--no-db`, `--log-level`.

### 5.6 Реестр и promotion

`ml/shared/sync_registry.py`:

| Функция                  |  Строки | Что делает                                                                                                                    |
| ------------------------ | ------: | ----------------------------------------------------------------------------------------------------------------------------- |
| `ensure_model`           |   19-38 | upsert `ml.models`                                                                                                            |
| `upsert_model_version`   |   41-72 | upsert `ml.model_versions`; `mlflow_version` сохраняется через `COALESCE`                                                     |
| `lock_model`             |   75-82 | `SELECT ... FOR UPDATE` на строку модели                                                                                      |
| `set_alias`              |  85-141 | снимает alias/is_active с других версий, ставит новый alias; `is_active=true` только для champion; обновляет `activated_when` |
| `get_champion`           | 144-157 | `alias='champion'` + join `ml.models`                                                                                         |
| `get_alias_version`      | 160-176 | MLflow version для alias                                                                                                      |
| `get_registered_version` | 179-195 | поиск записи по `mlflow_version`                                                                                              |
| `get_latest_version`     | 198-212 | последняя версия по `created_when DESC`                                                                                       |
| `list_versions`          | 215-228 | список версий модели                                                                                                          |

`ml/customers/promote.py` (`:31-112`):

```mermaid
sequenceDiagram
    participant CLI as "promote --version V"
    participant PG as "PostgreSQL"
    participant MLF as "MLflow"

    CLI->>PG: BEGIN; lock_model()
    CLI->>PG: SELECT version V
    alt версия не найдена
        CLI-->>CLI: SystemExit
    end
    CLI->>PG: previous = get_champion()
    opt есть mlflow_version у V или previous
        CLI->>MLF: set alias champion -> V.mlflow_version
        Note over CLI: запомнить старое значение для rollback
    end
    opt V был candidate с mlflow_version
        CLI->>MLF: delete alias candidate
    end
    CLI->>PG: set_alias(V, 'champion')
    CLI->>PG: COMMIT
    alt ошибка
        CLI->>MLF: rollback изменённых alias
    end
```

Особенности:

- PostgreSQL — источник истины для `candidate/champion`; MLflow alias
  синхронизируется отдельно.
- При ошибке изменения откатываются; если MLflow alias не удалось восстановить —
  бросается `RuntimeError` с требованием ручной сверки.
- Первая модель при обучении сразу становится `champion` (`train.py:400-404`);
  последующие — `candidate` до явного `promote`.

---

## 6. Batch prediction (`ml/customers/batch_predict.py`)

### 6.1 Загрузка модели (`load_model`, `:69-137`)

```mermaid
flowchart TD
    A["load_model(engine, prefer_mlflow)"] --> B["get_champion(conn)"]
    B -->|нет| C["get_latest_version(conn)<br/>warning"]
    B -->|есть| D["champion dict"]
    C -->|нет| E["RuntimeError: no model versions"]
    C -->|есть| D
    D --> F["feature_list = champion.feature_list<br/>или FEATURE_COLUMNS_AFTER_EDA"]
    F --> G{"prefer_mlflow?"}
    G -->|да| H["mlflow.sklearn.load_model<br/>models:/telco_churn@champion"]
    H -->|успех| I["model из MLflow"]
    H -->|ошибка| J["fallback на локальные артефакты"]
    G -->|нет| J
    J --> K["versions/&lt;version_id&gt;.pkl + .json"]
    J --> L["или churn_model.json + churn_model.pkl,<br/>если model_version_id совпадает"]
    K --> M["model + champion + feature_list +<br/>preprocessing_version"]
    L --> M
    I --> M
```

- Champion ищется **сначала в PostgreSQL** (`get_champion`), даже если модель
  потом грузится из MLflow registry — то есть PostgreSQL mirror обязателен.
- Если champion нет — fallback на последнюю версию (warning), чтобы можно было
  работать до promotion.
- `--from-mlflow` — попробовать MLflow, при ошибке fallback на локальный
  versioned/current artifact.
- `coerce_features` (`:140-147`) приводит категориальные колонки к `object`,
  остальные — к numeric (`errors="coerce"`).

### 6.2 Входные данные

- `feature_select` (`:60-66`) строит `SELECT customer_id, <feature_list>,
feature_hash, feature_schema_version FROM analytics.customer_churn_features`
  с экранированием идентификаторов (`quote_ident`, `:56-57`).
- `load_inputs` (`:150-157`) опционально фильтрует по `customer_id = ANY(:ids)`.
- `load_current_predictions` (`:160-170`) читает все текущие строки
  `ml.churn_predictions` в dict по `customer_id`.

### 6.3 Логика переиспользования (`trigger_for`, `:228-246`)

```mermaid
flowchart TD
    A["Есть текущий прогноз?"] -->|нет| B["initial"]
    A -->|да| C{"force?"}
    C -->|да| D["manual"]
    C -->|нет| E{"model_version_id изменился?"}
    E -->|да| F["new_model_version"]
    E -->|нет| G{"feature_hash или<br/>feature_schema_version изменились?"}
    G -->|да| H["data_changed"]
    G -->|нет| I["None → skipped"]
```

Порядок в коде: `force` → `initial` → `new_model_version` → `data_changed` →
`None`. При `None` клиент не пересчитывается, а в `prediction_run_items`
пишется `skipped`.

### 6.4 Обработка (`process_chunk`, `:249-324`)

1. Для всего чанка вызывается `model.predict_proba(chunk[feature_list])[:, 1]`
   (`:263-264`). Если inference упал — **весь чанк** помечается `failed`
   (`:265-272`), текущие прогнозы не меняются.
2. Для каждой строки:
   - вычисляется `trigger_for`;
   - при `None` — `skipped` в run items;
   - иначе вероятность, `risk_level(probability)` (`config.py:40-49`:
     `<0.30` Low, `<0.60` Medium, иначе High), собираются:
     - строка для `ml.churn_predictions` (upsert по `customer_id`);
     - строка для `ml.churn_prediction_history` (`ON CONFLICT DO NOTHING`,
       `:196-209`);
     - строка `prediction_run_items` (`success` / `skipped`, `:212-225`).
3. `current_rows` пишутся через `upsert_df` в одной транзакции с history и
   run items (`:318-322`).

Важно: `predict_proba` вызывается для всего чанка до фильтрации `trigger_for`,
поэтому пропущенные клиенты всё равно проходят через модель, но их записи в БД
не обновляются (кроме `skipped` item).

### 6.5 Run lifecycle (`run`, `:374-451`)

```mermaid
sequenceDiagram
    participant CLI as "batch_predict"
    participant PG as "PostgreSQL"
    participant M as "Модель"

    CLI->>PG: load_model (champion + artifact)
    CLI->>PG: load inputs (опционально filter ids)
    CLI->>PG: load_current_predictions()
    CLI->>PG: INSERT prediction_runs status=running
    loop chunks of chunk_size (default 1000)
        CLI->>M: predict_proba(chunk)
        CLI->>PG: BEGIN
        CLI->>PG: upsert churn_predictions
        CLI->>PG: insert history ON CONFLICT DO NOTHING
        CLI->>PG: insert prediction_run_items
        CLI->>PG: COMMIT
        alt ошибка чанка
            CLI->>PG: insert failed items для всего чанка
        end
    end
    CLI->>PG: UPDATE prediction_runs<br/>status = success / partial / failed
```

- `run`: сначала грузит модель, затем в соединении:
  - `--retry-run <uuid>` → `failed_customers` (`:360-371`) выбирает
    `customer_id` со статусом `failed` из указанного run; если таких нет —
    логирует и выходит; `notes = "retry of failed items from ..."`;
  - `--customer-id` → единственный id;
  - `--limit` → `features.head(limit)` уже после SQL-загрузки;
  - `--force` → пересчитать всё;
  - `--chunk-size` default 1000;
  - `--triggered-by` default `csr`;
  - `--from-mlflow` — грузить champion из MLflow registry.
- Каждый чанк — отдельная транзакция (`engine.begin()`); падение чанка не
  откатывает уже закоммиченные чанки, его клиенты помечаются `failed`.
- `finish_run` (`:327-357`):
  - `failed == 0` → `success`;
  - иначе если `processed + skipped == 0` → `failed`;
  - иначе → `partial`.
- CLI-аргументы — `parse_args`, `:454-468`.

### 6.6 Таблицы результатов

- `ml.churn_predictions` — актуальный срез (1 строка/клиент), обновляется
  upsert'ом; failed-клиент сохраняет предыдущий успешный прогноз.
- `ml.churn_prediction_history` — история по `(customer_id, model_version_id,
feature_hash)`; одинаковый вход не дублируется.
- `ml.prediction_runs` — агрегат запуска (total/processed/skipped/failed,
  status, triggered_by, notes).
- `ml.prediction_run_items` — детализация по каждому клиенту запуска
  (success/skipped/failed, trigger_reason, error_message), используется для retry.

---

## 7. Последовательность типового запуска

```powershell
# 1. Инициализация БД и полный ETL
python -m etl.customers.run --create-db --init-db --full

# 2. Проверка данных (опционально)
psql -U postgres -d telecom_intelligence -f sql/03_checks.sql

# 3. Split 70/15/15 (только labeled customers)
python -m ml.customers.split

# 4. Обучение: 4 модели, CV-поиск, выбор по validation ROC-AUC,
#    refit на train+val, тест, MLflow + PostgreSQL mirror
python -m ml.customers.train

# 5. Просмотр MLflow
docker compose up -d
# http://localhost:5000

# 6. Batch-предсказания текущим champion
python -m ml.customers.batch_predict

# 7. Повышение candidate до champion (по необходимости)
python -m ml.customers.promote --version churn_model-YYYYMMDDHHMMSS-abcdef

# 8. Инкрементальный ETL после изменения клиента
python -m etl.customers.run --simulate-change <customer_id>
python -m etl.customers.run --incremental

# 9. Повтор failed-клиентов из run
python -m ml.customers.batch_predict --retry-run <run_uuid>
```

---

## 8. Ключевые инварианты и ограничения

1. **Один champion / один candidate на модель** — гарантируется partial unique
   индексами в PostgreSQL и `lock_model` (`FOR UPDATE`), а не только логикой
   приложения.
2. **PostgreSQL mirror — обязательный источник выбора champion** для
   `batch_predict`: MLflow используется только для загрузки артефакта при
   `--from-mlflow`.
3. **Feature hash считается по 27 финальным признакам**, а не по всем 29
   колонкам feature-таблицы. Изменения `total_revenue` / `avg_mothly_long_dist`
   не вызывают пересчёт прогноза.
4. **`feature_schema_version` не входит в hash**, но сравнивается отдельно в
   `trigger_for`; смена версии схемы → `data_changed`.
5. **Unlabeled customers** (`target_churn IS NULL`) не попадают в split и
   обучение, но остаются в `analytics.customer_churn_features` и могут получать
   batch-предсказания.
6. **Ошибка одного клиента/чанка не откатывает весь run**: чанк изолирован
   транзакцией, failed items сохраняются для `--retry-run`.
7. **Ошибки MLflow/БД не валят обучение**: локальные артефакты сохраняются
   всегда; MLflow и mirror — best-effort с warning.
8. **Изменения клиента не запускают переобучение и не запускают прогноз
   автоматически** — это отдельные шаги (`ml.customers.train`,
   `ml.customers.batch_predict`).
9. **Обучение использует только CPU-оценщики scikit-learn**; GPU-путь в коде
   отсутствует (подробности — в обсуждении/при необходимости отдельный
   рефакторинг оценщиков и зависимостей сервинга).
