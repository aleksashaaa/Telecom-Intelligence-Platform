# Network Analytics — проектирование ERD

Документ фиксирует предлагаемую модель данных для network-части (TelecomTS).
Это дизайн-предложение: SQL-миграция и загрузчик ещё не написаны.

Исходные факты по данным (`data/network/telecomts_chunks.parquet`):

- 32 000 окон (fragments), 33 исходных файла `chunked.jsonl`, 11 сценариев;
- одно окно = 128 отсчётов при `sampling_rate = 10` Гц (12.7 c);
- 17 metadata/target-колонок + 187 числовых признаков;
- 16 числовых KPI + 2 протокольных KPI (`UL_Protocol`, `DL_Protocol`);
- target: `anomaly_exists` (1 235 аномалий / 3.86%), 11 типов аномалий;
- окна перекрываются (~75%), поэтому split делается по `file`, а не по строкам;
- сырые 128-точечные волны в parquet не хранятся: их можно восстановить по
  `file` + `chunk` из `chunked.jsonl`.

---

## 1. Что переиспользуем от customer-части

### Переиспользуем

| Объект                                        | Почему подходит                                                                                                                                                                                                                            |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ml.models`                                   | Таблица уже модель-агностична: `model_id`, `name`, `model_type`, `mlflow_model_name`. Добавляем строку `model_id='network_anomaly'` (или `telecomts_anomaly`)                                                                              |
| `ml.model_versions`                           | Уже хранит `model_version_id`, `mlflow_version`, `mlflow_run_id`, `feature_version`, `preprocessing_version`, `feature_list JSONB`, `alias candidate/champion`, `is_active`, `activated_when`. `feature_list` примет 187 network-признаков |
| partial unique indexes на `ml.model_versions` | Уже гарантируют один `champion` и один `candidate` на `model_id` — это работает и для network-модели                                                                                                                                       |
| MLflow + локальные артефакты                  | Тот же паттерн: MLflow tracking/registry + `ml/artifacts/versions/<version_id>.pkl/.json`; можно вынести общий `ml/shared/registry.py`                                                                                                     |
| `ml/shared/feature_hash.py`                | Не нужен для network: окна иммутабельны, вместо value-hash используем `feature_schema_version` (см. ниже)                                                                                                                                  |

### Не переиспользуем

| Customer-объект                                               | Причина                                                                                                                                                         |
| ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `core.*` (customers, billing, status, service_instances, ...) | Другая предметная область: нет клиентов, услуг и биллинга                                                                                                       |
| `analytics.customer_analytics`                                | Витрина по `customer_id`; у network единица наблюдения — `fragment_id`                                                                                          |
| `analytics.customer_churn_features`                           | Churn-признаки и `target_churn`; у network 187 других признаков и `anomaly_exists`                                                                              |
| `ml.churn_predictions`, `ml.churn_prediction_history`         | PK/FK завязаны на `customer_id` и `core.customers`, другая семантика                                                                                            |
| `ml.prediction_runs`, `ml.prediction_run_items`               | Сейчас customer-ориентированы (`total_customers`, `customer_id`). Менять их — ломать существующий churn-код; для network создаём свои таблицы в схеме `network` |
| `staging.import_batches`                                      | Формально generic, но в MVP достаточно `network.datasets` + `network.source_files`; использовать staging можно, если нужен единый аудит импортов                |
| `staging.etl_issues`                                          | Колонка `customer_id` и customer-ETL семантика                                                                                                                  |

**Итог:** общий только слой реестра моделей `ml.models` / `ml.model_versions`
(и, при желании, `staging.import_batches`). Все данные network кладём в новую
схему `network`.

---

## 2. Предлагаемая ERD

```mermaid
erDiagram
    ML_MODELS {
        varchar model_id PK
        varchar name
        varchar model_type
        varchar mlflow_model_name
        timestamptz created_when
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
    NETWORK_DATASETS {
        varchar dataset_id PK
        varchar name
        varchar dataset_version
        text source_url
        jsonb metadata
        timestamptz imported_at
    }
    NETWORK_SOURCE_FILES {
        varchar file_path PK
        varchar dataset_id FK
        varchar scenario
        char sha256
        integer n_windows
        varchar split
        integer split_seed
        timestamptz imported_at
    }
    NETWORK_KPIS {
        varchar kpi_id PK
        varchar name
        varchar data_type
        varchar category
        varchar unit
        text description
    }
    NETWORK_FRAGMENTS {
        varchar fragment_id PK
        varchar dataset_id FK
        varchar file_path FK
        integer chunk_index
        timestamptz start_time
        timestamptz end_time
        smallint sampling_rate_hz
        smallint num_timesteps
        varchar application
        varchar zone
        varchar mobility
        varchar congestion
        timestamptz created_when
    }
    NETWORK_FRAGMENT_FEATURES {
        varchar fragment_id PK
        varchar feature_schema_version
        double feature_columns
        timestamptz updated_at
    }
    NETWORK_ANOMALY_TYPES {
        varchar anomaly_type PK
        text description
    }
    NETWORK_FRAGMENT_ANOMALY_LABELS {
        varchar fragment_id PK
        boolean anomaly_exists
        varchar anomaly_type FK
        smallint duration_start
        smallint duration_end
        smallint duration_len
        smallint n_affected_kpis
    }
    NETWORK_ANOMALY_AFFECTED_KPIS {
        varchar fragment_id PK
        varchar kpi_id PK
    }
    NETWORK_FRAGMENT_PREDICTIONS {
        varchar fragment_id PK
        varchar model_version_id FK
        numeric anomaly_score
        boolean is_anomaly
        numeric threshold
        varchar trigger_reason
        varchar feature_schema_version
        varchar preprocessing_version
        timestamptz predicted_at
    }
    NETWORK_FRAGMENT_PREDICTION_HISTORY {
        bigserial prediction_id PK
        uuid run_id FK
        varchar fragment_id FK
        varchar model_version_id FK
        numeric anomaly_score
        boolean is_anomaly
        numeric threshold
        varchar trigger_reason
        varchar feature_schema_version
        varchar preprocessing_version
        timestamptz predicted_at
    }
    NETWORK_PREDICTION_RUNS {
        uuid run_id PK
        varchar model_version_id FK
        varchar status
        timestamptz started_at
        timestamptz finished_at
        integer total_fragments
        integer processed
        integer skipped
        integer failed
        varchar triggered_by
        text notes
    }
    NETWORK_PREDICTION_RUN_ITEMS {
        uuid run_id PK
        varchar fragment_id PK
        varchar status
        varchar trigger_reason
        text error_message
        timestamptz processed_at
    }

    ML_MODELS ||--o{ ML_MODEL_VERSIONS : "model_id"
    NETWORK_DATASETS ||--o{ NETWORK_SOURCE_FILES : "dataset_id"
    NETWORK_DATASETS ||--o{ NETWORK_FRAGMENTS : "dataset_id"
    NETWORK_SOURCE_FILES ||--o{ NETWORK_FRAGMENTS : "file_path"
    NETWORK_FRAGMENTS ||--|| NETWORK_FRAGMENT_FEATURES : "fragment_id"
    NETWORK_FRAGMENTS ||--|| NETWORK_FRAGMENT_ANOMALY_LABELS : "fragment_id"
    NETWORK_FRAGMENT_ANOMALY_LABELS ||--o{ NETWORK_ANOMALY_AFFECTED_KPIS : "fragment_id"
    NETWORK_KPIS ||--o{ NETWORK_ANOMALY_AFFECTED_KPIS : "kpi_id"
    NETWORK_ANOMALY_TYPES ||--o{ NETWORK_FRAGMENT_ANOMALY_LABELS : "anomaly_type"
    NETWORK_FRAGMENTS ||--o| NETWORK_FRAGMENT_PREDICTIONS : "fragment_id"
    ML_MODEL_VERSIONS ||--o{ NETWORK_FRAGMENT_PREDICTIONS : "model_version_id"
    NETWORK_FRAGMENTS ||--o{ NETWORK_FRAGMENT_PREDICTION_HISTORY : "fragment_id"
    ML_MODEL_VERSIONS ||--o{ NETWORK_FRAGMENT_PREDICTION_HISTORY : "model_version_id"
    ML_MODEL_VERSIONS ||--o{ NETWORK_PREDICTION_RUNS : "model_version_id"
    NETWORK_PREDICTION_RUNS ||--o{ NETWORK_PREDICTION_HISTORY : "run_id"
    NETWORK_PREDICTION_RUNS ||--o{ NETWORK_PREDICTION_RUN_ITEMS : "run_id"
    NETWORK_FRAGMENTS ||--o{ NETWORK_PREDICTION_RUN_ITEMS : "fragment_id"
```

> В `network.fragment_features` на диаграмме показаны только служебные колонки.
> Физически это широкая таблица: 187 числовых колонок признаков (`<KPI>__mean`,
> `__std`, `__p05`, `__p50`, `__p95`, `__min`, `__max`, `__range`, `__first`,
> `__last`, `__trend`, `__periodicity`, `__zero_share`, а также
> `UL_Protocol__share_*` / `DL_Protocol__share_*`).

---

## 3. Группы признаков в `network.fragment_features`

```mermaid
flowchart LR
    F["network.fragment_features<br/>fragment_id PK"] --> S["Признаки KPI<br/>14 KPI x 10 computed<br/>+ 3 shipped stats<br/>минус 3 constant zero_share"]
    F --> P["Protocol shares<br/>2 protocol KPI x 4<br/>(TCP, UDP, other, missing)"]
    F --> M["Служебные:<br/>feature_schema_version,<br/>updated_at"]
```

Детали:

- 14 feature KPI (после исключения дублей `PRBs_DL_Current`, `PRBs_UL_Current`):
  `RSRP`, `DL_BLER`, `DL_MCS`, `UL_BLER`, `UL_MCS`, `UL_NPRB`, `UL_SNR`,
  `TX_Bytes`, `RX_Bytes`, `Estimated_UL_Buffer`, `PRB_Utilization_DL`,
  `PRB_Utilization_UL`, `UL_NumberOfPackets`, `DL_NumberOfPackets`.
- Для каждого: shipped `mean`, `trend`, `periodicity` (3) + computed
  `std`, `min`, `p05`, `p50`, `p95`, `max`, `range`, `zero_share`, `first`, `last` (10).
- `zero_share` не хранится для `RSRP`, `UL_NPRB`, `UL_SNR` (константа 0).
- protocol shares: `UL_Protocol` и `DL_Protocol` × (`TCP`, `UDP`, `other`, `missing`).
- Итого 187 признаков; все `DOUBLE PRECISION NOT NULL` (в parquet нет NaN/inf).
- `feature_schema_version` (например `network-v1`) фиксирует состав/семантику
  признаков. Value-based `feature_hash` не храним: окно `fragment_id`
  иммутабельно, значения за тот же timestamp не меняются. Если в проде
  добавятся новые колонки/изменится расчёт признаков — поднимаем
  `feature_schema_version`, и это инвалидирует прогнозы (см. §4.6).

### Почему широкая таблица, а не EAV/нормализация

Вариант с `fragment_kpi_stats(fragment_id, kpi_id, stat_name, value)` даст
~32 000 × 187 = ~6 млн строк (или ~32 000 × 14 = 448 тыс. строк с 20 колонками),
но для инференса всё равно потребует pivot в DataFrame. Широкая таблица:

- 1:1 повторяет parquet и `feature_list` из `ml.model_versions`;
- проще для batch scoring и `SELECT <feature_list>`;
- соответствует customer-паттерну широкой `customer_churn_features`;
- 32 000 строк × 187 float — умеренный объём для PostgreSQL.

`network.kpis` при этом остаётся справочником для `affected_kpis` и описаний,
а не источником значений признаков.

---

## 4. Что где хранится и почему

### 4.1 `network.datasets`

Одна строка на датасет (`TELECOMTS_V1`): имя, версия, source URL, metadata JSONB,
время импорта. Нужна для provenance, если появится несколько версий/датасетов.

### 4.2 `network.source_files`

33 строки — по одной на `chunked.jsonl`.

- `file_path` — относительный путь (как колонка `file` в parquet).
- `scenario` — например `anomalous/jammer`; это metadata, **не признак**
  (кодирует классовую папку и приведёт к leakage).
- `sha256` — контроль импорта/идемпотентность.
- `n_windows` — количество окон в файле.
- `split` + `split_seed` — фиксирует файловый split (`train/validation/test`).
  По `create_splits.py` файлы группируются по наличию аномалий и делятся
  `8/2/2` (аномальные) и `15/3/3` (нормальные) при `seed=42`. Хранить split в
  БД нужно, чтобы train/validation/test были воспроизводимы и окна одного
  файла никогда не разъезжались по разным сплитам.

### 4.3 `network.fragments`

Центральная таблица-факт: одно окно = одна строка.

- `fragment_id` — существующий id из parquet (например
  `TELECOMTS_V1:anomalous/jammer:File:000000`). Длина — с запасом `VARCHAR(120)`,
  а не `VARCHAR(20)`, как в старом drawio.
- `source_file + chunk_index` — уникальная пара; позволяет восстановить сырую
  волну из `chunked.jsonl` без хранения 73 млн точек в PostgreSQL.
- `start_time`, `end_time`, `sampling_rate_hz`, `num_timesteps` — временные
  характеристики окна.
- `application`, `zone`, `mobility`, `congestion` — context labels из `labels`.
  Храним для анализа и фильтрации, но в baseline-модель не подаём (по EDA).

Индексы: `(source_file, chunk_index)` unique, `(start_time)`, `(file_path)`.

### 4.4 `network.kpis`

Справочник 18 KPI: 16 числовых + 2 протокольных. Поля: тип (`numeric` /
`categorical`), категория (`signal` / `traffic` / `resource` / `protocol`),
единица, описание. Нужен для читаемости `affected_kpis` и документации.

### 4.5 `network.fragment_anomaly_labels` + `network.anomaly_types` + `network.anomaly_affected_kpis`

Метки и outcome-метаданные, отдельно от `fragments` и `fragment_features`:

- `anomaly_exists BOOLEAN NOT NULL` — бинарный target;
- `anomaly_type` — FK на справочник, `none` для нормальных окон;
- `duration_start`, `duration_end`, `duration_len` — границы аномалии в шагах
  окна (0..127), `len = end - start + 1`;
- `n_affected_kpis` — денормализованный счётчик;
- `network.anomaly_affected_kpis(fragment_id, kpi_id)` — нормализованный список
  затронутых KPI (M:N).

Явное разделение гарантирует, что `anomaly_type`, duration и affected KPIs не
попадут случайно в `X` при обучении. Это outcome metadata (см.
`notebooks/network/02_ml_eda.ipynb`, раздел 6/10).

### 4.6 Prediction-слой (аналог customer `ml`, но в схеме `network`)

`network.fragment_predictions` — актуальный прогноз (одна строка на fragment):

- `fragment_id PK` → `network.fragments`;
- `model_version_id` → `ml.model_versions` (запись модели `network_anomaly`);
- `anomaly_score` — вероятность/скор модели (0..1);
- `is_anomaly` — бинарное решение по `threshold`;
- `threshold` — порог, выбранный на validation (например max recall при FPR ≤ target);
- `trigger_reason` — `initial` / `feature_schema_changed` / `new_model_version` / `manual`;
- `feature_schema_version`, `preprocessing_version`, `predicted_at`.

Value-based `feature_hash` не нужен: для network `fragment_id` — это
фиксированное окно с фиксированным timestamp, его значения не переписываются.
Переиспользование прогноза проверяем по
`(model_version_id, feature_schema_version, preprocessing_version)`:

```text
нет прогноза                     → initial
--force                          → manual
model_version_id изменился       → new_model_version
feature_schema_version изменился → feature_schema_changed
иначе                            → skipped
```

Если в проде появятся новые колонки/признаки для тех же timestamp — меняется
`feature_schema_version`, и все окна пересчитываются. Если меняется только
код расчёта признаков без изменения состава колонок, версию схемы всё равно
нужно поднять вручную (контракт: `feature_schema_version` = версия
feature engineering, а не только список имён).

`network.fragment_prediction_history` — история с уникальностью
`(fragment_id, model_version_id, feature_schema_version)` и `run_id`; повторный
прогноз с теми же версиями не дублируется. Если нужен аудит целостности
исходников — используем `network.source_files.sha256` на уровне файла, а не
хеш значений каждого окна.

`network.prediction_runs` и `network.prediction_run_items` — аудит batch-запусков:
статусы `success/skipped/failed`, счётчики, ошибки по каждому fragment, retry
failed-элементов (тот же паттерн, что `--retry-run` в customer).

---

## 5. Как данные попадают в БД

```mermaid
flowchart TD
    J["33 x chunked.jsonl"] --> B["ml/network/build_dataset.py<br/>32 000 окон x 204 колонки"]
    B --> P["data/network/telecomts_chunks.parquet"]
    P --> S["ml/network/create_splits.py<br/>определяет split по file"]
    P --> L["Будущий loader (etl/network/load.py)"]
    S --> L
    L --> D["network.datasets"]
    L --> SF["network.source_files<br/>+ split"]
    L --> F["network.fragments"]
    L --> FF["network.fragment_features"]
    L --> AL["network.fragment_anomaly_labels"]
    L --> AK["network.anomaly_affected_kpis"]
```

Порядок загрузки:

1. `network.datasets` — один раз.
2. `network.kpis`, `network.anomaly_types` — seed-справочники.
3. `network.source_files` — 33 файла + split assignment.
4. `network.fragments` — 32 000 окон.
5. `network.fragment_features` — 187 признаков + `feature_schema_version` на окно.
6. `network.fragment_anomaly_labels` + `anomaly_affected_kpis` — метки.

Обучение при этом может читать как parquet (текущий пайплайн), так и БД — по
одному и тому же контракту колонок `feature_list` из `ml.model_versions`.

---

## 6. Что не входит в MVP

- **Сырые 128-точечные временные ряды в PostgreSQL.** Это ~32 000 × 18 × 128
  значений; храним только ссылку `source_file + chunk_index` и метаданные.
  Если понадобится график волны в UI — читаем из `chunked.jsonl`/объектного
  хранилища по требованию или добавляем отдельное хранилище.
- **Группировка окон в инциденты/события.** Окна перекрываются на ~75%; один
  реальный инцидент может покрывать много соседних аномальных окон. Если нужен
  operational alert/ticket workflow — позже добавим `network.anomaly_incidents`
  (start/end time, status, ticket_id) и связь M:N с fragments. В MVP оставляем
  только window-level predictions.
- **Отдельные `TICKETS` / `DETECTED_ANOMALIES`**, как в старом
  `Network_ERD.drawio`, пока не нужны: в текущем репозитории нет ticket-модуля.
- **Мультиклассовая модель по `anomaly_type`.** Схема уже хранит `anomaly_type`
  в labels и `ml.model_versions` поддерживает сколько угодно моделей; можно
  добавить отдельный `model_id` без изменения ERD.

---

## 7. Отличия от старого `documentation/Network_ERD.drawio`

В старом наброске были дубли `MODELS` / `MODEL_VERSIONS` и таблица
`FRAGMENT_KPI_STATS` с 7 статистиками. В предлагаемом варианте:

- реестр моделей вынесен в существующие `ml.models` / `ml.model_versions`
  (без дублей);
- `FRAGMENT_KPI_STATS` заменена на `network.fragment_features` с полным набором
  из 187 колонок (шипнутые + вычисленные + protocol shares), плюс
  `feature_schema_version` (без value-hash);
- добавлены `source_files` (с split), `anomaly_types`, `anomaly_affected_kpis`;
- prediction-слой повторяет проверенный customer-паттерн: current, history,
  runs, run_items, trigger_reason, retry;
- `fragment_id` расширен до разумной длины, `detected_anomalies/ticks`
  отложены до появления реального operational-требования.

---

## 8. Открытые решения (нужно подтвердить перед SQL)

1. **Форматы признаков**: широкая `network.fragment_features` (рекомендую)
   против нормализованной `fragment_kpi_stats` по `(fragment_id, kpi_id)`.
2. **Operational events/incidents**: делать ли `anomaly_incidents` сейчас или
   ограничиться window-level прогнозами и добавить позже.
3. **Где хранить split**: в `network.source_files.split` (рекомендую) или
   отдельной таблицей `network.split_assignments` с историей пересчётов.
