# Network ETL — план реализации

План создания загрузчика network-данных по образцу customer ETL.
Статус: **план, код ещё не написан**. Основа — [`network_erd.md`](network_erd.md).

## 1. Цель и границы

- Добавить в `etl/network/` полноценный ETL для TelecomTS: parquet → валидация →
  PostgreSQL (`network.*`).
- Переиспользовать инфраструктуру `etl/shared`: `db.py`, `config.py`,
  `issues.py`, `load.py`.
- Не смешивать network и customer: `core.*`, `analytics.*`,
  `core.data_change_log` не используются.
- Переиспользовать только `ml.models` / `ml.model_versions`; prediction-слой
  создаётся в схеме `network` по ERD, но ETL его не заполняет.
- Окна иммутабельны: `feature_hash`, change log и `--incremental` не нужны.
  Повторный запуск — идемпотентный upsert по исходному датасету.

## 2. Что уже есть и чего не хватает

Есть:

- `data/network/telecomts_chunks.parquet` — 32 000 строк × 204 колонки
  (17 metadata/target + 187 признаков);
- `data/network/splits/{train,validation,test}.parquet` — файловый split;
- `ml/network/build_dataset.py`, `ml/network/create_splits.py`;
- `documentation/network_erd.md` и обновлённый `Network_ERD.drawio`;
- `etl/network/__init__.py` — пока только заглушка.

Нет:

- `network` в `sql/01_schema.sql` и справочников в `sql/02_seed.sql`;
- `etl/network/{config,pipeline,load,run}.py`;
- проверок `network.*` в `sql/03_checks.sql`;
- README для `etl/network`.

Особенности исходного parquet, которые надо учесть:

- `sampling_rate_hz` и `num_timesteps` в parquet **отсутствуют**. Берём
  константы `10` и `128` из `config.py` и валидируем по `start_time`/`end_time`
  (`round((end - start).seconds * rate) + 1 == 128`). В исходных
  `chunked.jsonl` поле `sampling_rate` есть;
- `start_time`/`end_time` — строки, парсим в timezone-aware timestamps;
- `duration_start`/`duration_end` — float с NaN у нормальных окон; приводим к
  nullable int;
- `affected_kpis` — строка через `;`, для нормальных окон пустая; разворачиваем
  в M:N;
- `anomaly_type='none'` у нормальных окон; в справочник `network.anomaly_types`
  кладём 11 типов + строку `none`;
- 187 признаков имеют mixed-case имена (`RSRP__mean`,
  `UL_Protocol__share_TCP`). `insert_df`/`upsert_df` экранируют имена через
  `quote_ident`, поэтому в SQL колонки должны быть созданы в кавычках с точным
  регистром (иначе PostgreSQL сохранит их в lowercase и загрузка упадёт);
- в справочнике `network.kpis` — 18 KPI (16 numeric + 2 protocol), включая
  `PRBs_DL_Current` / `PRBs_UL_Current`; в `fragment_features` этих двух KPI
  нет, т.к. они дублируют `PRB_Utilization_*`.

## 3. Целевая структура

```text
etl/network/
  __init__.py
  config.py     # пути, dataset/model constants, справочники KPI/типов, список 187 признаков
  pipeline.py   # чтение parquet/splits, валидация, сборка NetworkFrames
  load.py       # upsert/insert в network.*
  run.py        # CLI: --dry-run / --init-db / --full
  README.md     # описание модуля (после реализации)

sql/
  01_schema.sql # + CREATE SCHEMA network + 12 таблиц + индексы/constraints
  02_seed.sql   # + network.kpis, network.anomaly_types (зеркало config)
  03_checks.sql # + проверки network.*
```

Нужно небольшое расширение shared:

- `etl/shared/load.py::upsert_df` — добавить необязательный `json_columns`
  (как у `insert_df`), чтобы загружать `network.datasets.metadata` JSONB без
  ручной сериализации. Изменение обратно совместимое.

## 4. Схема БД

Добавить в `sql/01_schema.sql`:

```sql
CREATE SCHEMA IF NOT EXISTS network;
```

Таблицы (12 network + 2 переиспользуемые `ml.*` из ERD):

1. `network.datasets`
2. `network.source_files`
3. `network.kpis`
4. `network.anomaly_types`
5. `network.fragments`
6. `network.fragment_features` — широкая: `fragment_id`,
   `feature_schema_version`, `updated_at` + 187 `DOUBLE PRECISION NOT NULL`
   колонок в кавычках с точными именами.
7. `network.fragment_anomaly_labels`
8. `network.anomaly_affected_kpis`
9. `network.fragment_predictions`
10. `network.fragment_prediction_history`
11. `network.prediction_runs`
12. `network.prediction_run_items`

Ограничения и индексы:

- `network.fragments`: PK `fragment_id`, FK на `datasets` и `source_files`,
  `UNIQUE (file_path, chunk_index)`, индексы по `start_time` и `file_path`;
- `fragment_features` / `fragment_anomaly_labels`: PK `fragment_id` + FK на
  `fragments` (`ON DELETE CASCADE` на усмотрение, как в customer — без
  каскада для фактов, но для 1:1 допустимо);
- `anomaly_affected_kpis`: PK `(fragment_id, kpi_id)`, FK на `fragments`,
  `kpis`;
- `fragment_anomaly_labels`: FK `anomaly_type` на `anomaly_types`;
- `fragment_prediction_history`: `UNIQUE (fragment_id, model_version_id,
feature_schema_version)`;
- `prediction_run_items`: PK `(run_id, fragment_id)`;
- CHECK на статусы (`success/skipped/failed`), `trigger_reason`
  (`initial/feature_schema_changed/new_model_version/manual`) и диапазоны
  score/threshold — по аналогии с `ml.churn_*`.

`sql/02_seed.sql`:

- `network.kpis` — 18 строк (id, name, data_type, category, unit, description);
- `network.anomaly_types` — 11 типов аномалий + `none`;
- строку `ml.models` для `network_anomaly` на этапе ETL **не создаём** — её
  зарегистрирует обучение/`promote` при появлении модели;
- канонический источник справочников — `etl/network/config.py`; SQL-seed
  зеркалирует его для `--init-db` и ручного развёртывания, как у customer.

`sql/03_checks.sql`: добавить row counts, проверки сирот, соответствие
`n_affected_kpis` числу строк в `anomaly_affected_kpis`, отсутствие NULL/NaN в
признаках, покрытие всех fragments features/labels, непротиворечивость
`anomaly_exists` / `anomaly_type` / duration.

## 5. `etl/network/config.py`

- `DEFAULT_INPUT = PROJECT_ROOT / "data/network/telecomts_chunks.parquet"`;
- `DEFAULT_SPLITS_DIR = PROJECT_ROOT / "data/network/splits"`;
- `DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data/processed/network"`;
- `RAW_SOURCE_ROOT = PROJECT_ROOT / "data/TelecomTS"` — для `sha256` исходных
  `chunked.jsonl`;
- `DATASET_ID = "TELECOMTS_V1"`, `DATASET_NAME`, `DATASET_VERSION`,
  `FEATURE_SCHEMA_VERSION = "network-v1"`;
- `SAMPLING_RATE_HZ = 10`, `NUM_TIMESTEPS = 128`, `SPLIT_SEED = 42`;
- `NUMERIC_KPIS` (16), `PROTOCOL_KPIS` (2), `REDUNDANT_KPIS` (2),
  `FEATURE_KPIS` (14), `SHIPPED_STATS` (3), `COMPUTED_FEATURES` (10),
  `CONSTANT_ZERO_SHARE_KPIS` (3), `PROTOCOL_SHARE_KINDS` (4);
- `FEATURE_COLUMNS` — программно собирается в том же порядке, что в
  `build_dataset.py`, и проверяется на длину 187;
- `METADATA_COLUMNS` / `LABEL_COLUMNS` / `NON_FEATURE_COLUMNS` — явный контракт
  колонок parquet;
- `KPIS` — 18 записей справочника; `ANOMALY_TYPES` — 11 + `none`.

## 6. `etl/network/pipeline.py`

Чистые функции без БД:

1. `read_parquet(input_path)`:
   - читает parquet;
   - проверяет, что набор колонок совпадает с
     `METADATA_COLUMNS + FEATURE_COLUMNS` (не больше и не меньше);
   - проверяет `fragment_id` на уникальность;
   - проверяет, что все 187 признаков заполнены и конечны (нет NaN/inf);
   - парсит `start_time`/`end_time`, проверяет длительность окна по
     `SAMPLING_RATE_HZ`/`NUM_TIMESTEPS`;
   - нормализует labels: `anomaly_type='none'` при `anomaly_exists=False`,
     nullable int для duration, разбирает `affected_kpis` и проверяет, что все
     KPI есть в справочнике.
2. `read_split_assignments(splits_dir, fragments)`:
   - читает `train/validation/test.parquet`;
   - строит `file → split`, проверяет, что файл не попал в два split, что все
     файлы из parquet есть в split и `fragment_id` в split совпадают с
     parquet;
   - `split_seed` берётся из `config.SPLIT_SEED` (сейчас split строится с
     `seed=42`).
3. `build_network_frames(frame, splits)` → `@dataclass NetworkFrames`:
   - `datasets` — 1 строка (`DATASET_ID`, name, version, source_url, metadata
     JSONB, `imported_at`);
   - `source_files` — 33 строки (`file_path`, `dataset_id`, `scenario`,
     `sha256` исходного `chunked.jsonl`, `n_windows`, `split`, `split_seed`,
     `imported_at`);
   - `fragments` — 32 000 строк (`fragment_id`, `dataset_id`, `file_path`,
     `chunk_index`, `start_time`, `end_time`, `sampling_rate_hz`,
     `num_timesteps`, `application`, `zone`, `mobility`, `congestion`,
     `created_when`);
   - `fragment_features` — 32 000 × (1 + 187 + 2) колонок:
     `fragment_id`, 187 признаков, `feature_schema_version`, `updated_at`;
   - `fragment_anomaly_labels` — 32 000 строк (`fragment_id`,
     `anomaly_exists`, `anomaly_type`, `duration_start`, `duration_end`,
     `duration_len`, `n_affected_kpis`);
   - `anomaly_affected_kpis` — M:N строки `(fragment_id, kpi_id)` для
     аномальных окон;
   - `kpis`, `anomaly_types` — справочники из `config.py`.
4. `run_checks(...)` — собирает `IssueCollector` (shared):
   - ошибки контракта (колонки, дубликаты, пустые признаки, неизвестные KPI,
     несовпадение duration/len/count, неполное покрытие split) — критичные,
     выбрасываем исключение до записи в БД;
   - предупреждения (например, неожиданное число файлов/окон) — логируются и
     попадают в dry-run JSON.

Отдельной таблицы `network.etl_issues` в ERD нет, поэтому в БД issues не
пишем: критичные проверки останавливают загрузку, dry-run сохраняет
`etl_issues.csv`.

## 7. `etl/network/load.py`

Загрузка в одной транзакции (`with engine.begin()`), строго в порядке ERD:

1. `network.kpis` — `upsert_df(..., ["kpi_id"])`;
2. `network.anomaly_types` — `upsert_df(..., ["anomaly_type"])`;
3. `network.datasets` — `upsert_df(..., ["dataset_id"], json_columns=("metadata",))`;
4. `network.source_files` — `upsert_df(..., ["file_path"])`;
5. `network.fragments` — `upsert_df(..., ["fragment_id"])`;
6. `network.fragment_features` — `upsert_df(..., ["fragment_id"])`;
7. `network.fragment_anomaly_labels` — `upsert_df(..., ["fragment_id"])`;
8. `network.anomaly_affected_kpis` — удалить строки для загружаемых
   `fragment_id` и вставить заново через `insert_df` (чтобы исчезнувшие KPI не
   оставались после повторной загрузки).

Функция возвращает `dict[str, int]` с count по таблицам. `staging.import_batches`
не используем: его семантика customer-ориентирована, а в ERD для network
предусмотрены `network.datasets` / `network.source_files`.

Идемпотентность: повторный `--full` обновляет существующие строки по ключам,
`sha256` и `n_windows` в `source_files` показывают, менялся ли исходник.
Принудительных `DELETE` по всему датасету нет.

## 8. `etl/network/run.py`

CLI по образцу `etl/customers/run.py`:

```powershell
# Проверка без PostgreSQL: CSV-превью и etl_summary.json
python -m etl.network.run --dry-run

# Создать БД/схему и загрузить датасет
python -m etl.network.run --create-db --init-db --full
```

Флаги: `--input`, `--splits-dir`, `--source-root`, `--output-dir`,
`--database-url`, `--dry-run`, `--create-db`, `--init-db`, `--full`,
`--log-level`.

Что делает `run.py`:

- `--dry-run`: `read_parquet` → `read_split_assignments` →
  `build_network_frames` → `run_checks`; пишет CSV по таблицам в
  `data/processed/network/` и `etl_summary.json` (shape, counts, split summary,
  target balance, issue_counts);
- `--init-db`: выполняет `sql/01_schema.sql` и `sql/02_seed.sql` через
  `etl.shared.db.init_schema`;
- `--full`: строит фреймы, вызывает `load`, логирует counts. Если `--full` не
  указан и других действий нет — ведёт себя как `--full` (как у customer);
- `--create-db` работает только вместе с `--init-db`.

`--incremental` и `--simulate-change` не реализуем: у network нет change log,
а окна не редактируются приложением.

## 9. Проверки и тесты

После реализации прогнать:

- `python -m compileall etl ml`;
- `python -m etl.network.run --dry-run` — 32 000 fragments, 32 000 features,
  32 000 labels, 33 source_files, 18 kpis, 12 anomaly_types, 1 235 аномалий,
  split train/validation/test без пересечений;
- `python -m etl.network.run --create-db --init-db --full` на локальной БД;
- `psql ... -f sql/03_checks.sql` — network-секции без проблемных строк;
- повторный `--full` — count не меняются, дублей нет;
- `pytest` — добавить тесты на config/pipeline (число и порядок 187 признаков,
  разбор affected_kpis, duration/labels, split coverage, dry-run на маленьком
  срезе или на реальном parquet). Учесть, что существующий
  `tests/test_network_cv.py` уже сейчас импортирует отсутствующие
  `ml.network.config` / `ml.network.cv` — это не следствие ETL-работы, в плане
  ETL его не чиним.

## 10. Порядок реализации

1. SQL: `01_schema.sql` (schema + 12 таблиц + индексы), `02_seed.sql`
   (kpis, anomaly_types), `03_checks.sql`.
2. `etl/shared/load.py`: `json_columns` в `upsert_df`.
3. `etl/network/config.py` + `pipeline.py` + `run.py --dry-run`.
4. `etl/network/load.py` + `run.py --full`.
5. Тесты, `etl/network/README.md`, обновление root `README.md` и статуса в
   `documentation/network_erd.md` («SQL и loader реализованы»).

## 11. Решения, которые нужно подтвердить перед кодом

1. **Регистр имён признаков**: сохраняем mixed-case как в parquet и создаём
   колонки в SQL в кавычках (рекомендую) vs приводим все имена к lowercase в
   ETL и в `feature_list`.
2. **Источник split для БД**: читать готовые `data/network/splits/*.parquet`
   (рекомендую — гарантирует совпадение с обучением) vs пересчитывать
   распределение файлов с `seed=42` внутри ETL.
3. **`anomaly_type` для нормальных окон**: строка `none` в
   `network.anomaly_types` (рекомендую, соответствует ERD) vs nullable FK.
4. **Аудит импорта**: только `network.datasets`/`source_files` (рекомендую, по
   ERD) vs дополнительная таблица `network.etl_issues` для хранения issues.
5. **`ml.models`**: строка `network_anomaly` создаётся при обучении/promote
   (рекомендую) vs seed в `sql/02_seed.sql` уже сейчас.
