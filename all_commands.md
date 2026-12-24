# Все команды проекта

Справочник по всем CLI-командам, SQL-проверкам, тестам и вспомогательным
операциям для работы через **Docker Compose** из корня проекта
(`Telecom-Intelligence-Platform`).

---

## 0. Подготовка окружения и Docker Compose

### Переменные окружения

```bash
# Linux / macOS (bash / zsh)
cp -n .env.local.example .env
```

```powershell
# Windows (PowerShell)
if (-not (Test-Path .env)) { Copy-Item .env.local.example .env }
```

### Сборка и запуск стека

Сервисы в [docker-compose.yml](docker-compose.yml): `postgres` (`5432`),
`backend` (`8000`), `frontend` (`5173`), `mlflow` (`5000`), `mlflow-db`, `tools`.

```bash
# Собрать образы (последовательно, чтобы не перегружать RAM) и запустить стек
COMPOSE_PARALLEL_LIMIT=1 docker compose build
docker compose up -d

# Или одной командой (если достаточно RAM)
docker compose up -d --build

# Статус контейнеров
docker compose ps

# Логи конкретного сервиса (mlflow, backend, frontend, postgres, tools)
docker compose logs -f mlflow

# Пересоздать / перезапустить отдельный сервис
docker compose up -d mlflow
docker compose restart mlflow
```

Остановка:

```bash
# Остановить контейнеры (данные в volumes сохраняются)
docker compose down

# Осторожно: остановить и удалить volumes БД и MLflow
docker compose down -v
```

### Удобные алиасы для текущей сессии терминала

**Linux / macOS (`bash` / `zsh`):**

```bash
dbq() { docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c "$1"; }
app() { docker compose exec -T tools python "$@"; }
mlflow-cli() { docker compose exec -T tools python -m mlflow "$@"; }
```

**Windows (`PowerShell`):**

```powershell
function dbq([string]$Sql) { docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c $Sql }
function app { docker compose exec -T tools python @args }
function mlflow-cli { docker compose exec -T tools python -m mlflow @args }
```

> Если не объявлять функции, заменяйте вручную:
> - `app -m ...` → `docker compose exec -T tools python -m ...`
> - `dbq "..."` → `docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c "..."`
> - `mlflow-cli ...` → `docker compose exec -T tools python -m mlflow ...`

### Проверка сервисов

```bash
curl -s http://localhost:8000/health   # backend
curl -s http://localhost:5000/health   # mlflow
curl -s http://localhost:5173/health   # frontend
```

Веб-интерфейсы:
- Frontend: `http://localhost:5173`
- Backend API / Swagger: `http://localhost:8000/docs`
- MLflow UI: `http://localhost:5000`

---

# 1. Customer: ETL

Модуль: `app -m etl.customers.run`

| Флаг | Назначение |
|---|---|
| `--data-dir PATH` | Папка с тремя Excel-файлами; по умолчанию `data/customer_raw` |
| `--output-dir PATH` | Куда писать dry-run CSV/JSON; по умолчанию `data/processed` |
| `--database-url URL` | PostgreSQL URL; по умолчанию из окружения контейнера (`postgres:5432`) |
| `--dry-run` | Прочитать Excel, построить превью и CSV/JSON, не меняя БД |
| `--init-db` | Выполнить `sql/01_schema.sql` и `sql/02_seed.sql` |
| `--create-db` | Создать целевую БД, если её нет (использовать с `--init-db`) |
| `--full` | Полная загрузка из трёх Excel-файлов |
| `--incremental` | Обработать `Pending`/`Failed` строки из `core.data_change_log` |
| `--simulate-change [CUSTOMER_ID]` | Имитировать изменение клиента и записать `Pending` в outbox |
| `--limit N` | Максимум change-log строк за один `--incremental` |
| `--log-level LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

Примеры:

```bash
# Dry-run без записи в БД
app -m etl.customers.run --dry-run --log-level INFO

# Dry-run в отдельную папку внутри контейнера
app -m etl.customers.run --dry-run --output-dir /tmp/customer_demo --log-level INFO

# Создать БД/схемы и выполнить полную загрузку
app -m etl.customers.run --create-db --init-db --full --log-level INFO

# Только инициализация схем
app -m etl.customers.run --create-db --init-db --log-level INFO

# Полная загрузка без инициализации схем
app -m etl.customers.run --full --log-level INFO

# Имитировать изменение конкретного клиента
app -m etl.customers.run --simulate-change 0274-JKUJR --log-level INFO

# Имитировать изменение первого клиента из БД
app -m etl.customers.run --simulate-change --log-level INFO

# Обработать накопившиеся изменения
app -m etl.customers.run --incremental --log-level INFO

# Обработать не больше 10 change-log строк
app -m etl.customers.run --incremental --limit 10 --log-level INFO

# Явный URL БД
app -m etl.customers.run --full --database-url "postgresql+psycopg2://postgres:postgres@postgres:5432/telecom_intelligence"
```

---

# 2. Customer: splits и ML

## 2.1. Split

Модуль: `app -m ml.customers.split`

| Флаг | Назначение |
|---|---|
| `--input PATH` | Готовый Parquet/CSV вместо таблицы БД |
| `--output-dir PATH` | Куда писать `train/validation/test.parquet`; по умолчанию `data/processed/splits` |
| `--database-url URL` | PostgreSQL URL |
| `--log-level LEVEL` | Уровень логов |

```bash
app -m ml.customers.split --log-level INFO
app -m ml.customers.split --output-dir /tmp/customer_splits --log-level INFO
```

## 2.2. Training

Модуль: `app -m ml.customers.train`

| Флаг | Назначение |
|---|---|
| `--splits-dir PATH` | Папка со сплитами; по умолчанию `data/processed/splits` |
| `--output-dir PATH` | Папка для версионированных артефактов; по умолчанию `ml/artifacts` |
| `--database-url URL` | PostgreSQL URL |
| `--no-mlflow` | Не логировать в MLflow |
| `--no-db` | Не писать зеркало версии в PostgreSQL |
| `--log-level LEVEL` | Уровень логов |

```bash
# Полное обучение: MLflow + PostgreSQL registry
app -m ml.customers.train --log-level INFO

# Только локальные артефакты
app -m ml.customers.train --no-mlflow --no-db --log-level INFO
```

Внимание: обучение обновляет `ml/artifacts/churn_model.pkl/.json` и создаёт
`ml/artifacts/versions/<model_version_id>.pkl/.json`. При `--no-db` версия не
попадает в `ml.model_versions`.

## 2.3. Batch prediction

Модуль: `app -m ml.customers.batch_predict`

| Флаг | Назначение |
|---|---|
| `--database-url URL` | PostgreSQL URL |
| `--chunk-size N` | Размер чанка; по умолчанию 1000 |
| `--limit N` | Обработать только первых N клиентов |
| `--customer-id ID` | Обработать одного клиента |
| `--retry-run UUID` | Повторить только failed-элементы указанного запуска |
| `--force` | Пересчитать даже при совпадении hash/версии модели |
| `--from-mlflow` | Загрузить champion из MLflow Registry вместо локального артефакта |
| `--triggered-by VALUE` | Кто инициировал запуск; по умолчанию `csr` |
| `--log-level LEVEL` | Уровень логов |

```bash
# Обычный запуск (reuse неизменившихся клиентов)
app -m ml.customers.batch_predict --log-level INFO

# Один клиент
app -m ml.customers.batch_predict --customer-id 0274-JKUJR --log-level INFO

# Принудительный пересчёт одного клиента
app -m ml.customers.batch_predict --customer-id 0274-JKUJR --force --log-level INFO

# Ограниченная выборка
app -m ml.customers.batch_predict --limit 10 --log-level INFO

# Другой размер чанка
app -m ml.customers.batch_predict --chunk-size 500 --log-level INFO

# Загрузить champion из MLflow
app -m ml.customers.batch_predict --from-mlflow --log-level INFO

# Повторить failed-элементы запуска
app -m ml.customers.batch_predict --retry-run <run_uuid> --log-level INFO

# Другой инициатор
app -m ml.customers.batch_predict --triggered-by scheduler --log-level INFO
```

## 2.4. Promote

Модуль: `app -m ml.customers.promote`

| Флаг | Назначение |
|---|---|
| `--version VERSION` | Обязательный `model_version_id` для продвижения |
| `--model-id ID` | По умолчанию `churn_model` |
| `--database-url URL` | PostgreSQL URL |
| `--mlflow-model-name NAME` | По умолчанию `telco_churn` |
| `--log-level LEVEL` | Уровень логов |

```bash
app -m ml.customers.promote --version <model_version_id> --log-level INFO
```

---

# 3. Network: данные, splits и ETL

## 3.1. Сборка parquet из TelecomTS

Модуль: `app -m ml.network.build_dataset`

| Флаг | Назначение |
|---|---|
| `-o PATH`, `--out PATH` | Выходной parquet; по умолчанию `data/network/telecomts_chunks.parquet` |
| `-r PATH`, `--root PATH` | Корень TelecomTS; по умолчанию `data/TelecomTS` |

```bash
app -m ml.network.build_dataset
app -m ml.network.build_dataset --out /tmp/telecomts_chunks.parquet --root data/TelecomTS
```

## 3.2. File-grouped splits

Модуль: `app -m ml.network.split`

| Флаг | Назначение |
|---|---|
| `--input PATH` | Исходный parquet; по умолчанию `data/network/telecomts_chunks.parquet` |
| `--output-dir PATH` | Куда писать сплиты; по умолчанию `data/network/splits` |
| `--seed N` | Seed; по умолчанию 42 |
| `--verify-db` | Сверить назначения файлов со `network.source_files.split` |
| `--database-url URL` | PostgreSQL URL |
| `--log-level LEVEL` | Уровень логов |

```bash
# Пересоздать train/validation/test parquet
app -m ml.network.split --log-level INFO

# Создать сплиты и сверить их с БД (после etl.network.run --full)
app -m ml.network.split --verify-db --log-level INFO

# Другой seed и папка
app -m ml.network.split --seed 42 --output-dir /tmp/network_splits --log-level INFO
```

## 3.3. Network ETL

Модуль: `app -m etl.network.run`

| Флаг | Назначение |
|---|---|
| `--input PATH` | Parquet; по умолчанию `data/network/telecomts_chunks.parquet` |
| `--splits-dir PATH` | Папка сплитов; по умолчанию `data/network/splits` |
| `--source-root PATH` | Корень исходных `chunked.jsonl`; по умолчанию `data/TelecomTS` |
| `--output-dir PATH` | Папка dry-run CSV/JSON; по умолчанию `data/processed/network` |
| `--database-url URL` | PostgreSQL URL |
| `--dry-run` | Проверить parquet/splits и записать CSV/JSON без БД |
| `--init-db` | Выполнить `sql/01_schema.sql` и `sql/02_seed.sql` |
| `--create-db` | Создать БД, если её нет (с `--init-db`) |
| `--full` | Upsert metadata в `network.datasets/source_files/fragments` |
| `--log-level LEVEL` | Уровень логов |

```bash
# Dry-run без записи в БД
app -m etl.network.run --dry-run --log-level INFO

# Dry-run в отдельную папку
app -m etl.network.run --dry-run --output-dir /tmp/network_demo --log-level INFO

# Создать БД/схемы и загрузить metadata
app -m etl.network.run --create-db --init-db --full --log-level INFO

# Только инициализировать схемы
app -m etl.network.run --create-db --init-db --log-level INFO

# Повторный идемпотентный upsert metadata
app -m etl.network.run --full --log-level INFO

# Другой parquet
app -m etl.network.run --input /tmp/telecomts_chunks.parquet --dry-run --log-level INFO
```

---

# 4. Network: ML

## 4.1. Training

Модуль: `app -m ml.network.train`

| Флаг | Назначение |
|---|---|
| `--splits-dir PATH` | Папка сплитов; по умолчанию `data/network/splits` |
| `--output-dir PATH` | Папка артефактов; по умолчанию `ml/artifacts/network` |
| `--database-url URL` | PostgreSQL URL |
| `--no-mlflow` | Не логировать в MLflow |
| `--no-db` | Не писать версию в PostgreSQL |
| `--search-iterations N` | Число случайных настроек на модель; по умолчанию 8 |
| `--cv-folds N` | Число grouped CV фолдов; по умолчанию 5 |
| `--log-level LEVEL` | Уровень логов |

```bash
# Полное обучение: MLflow + PostgreSQL mirror (по умолчанию 8 итераций, 5 фолдов)
app -m ml.network.train --log-level INFO

# Быстрый прогон с MLflow и PostgreSQL (~1 минута)
app -m ml.network.train --search-iterations 1 --log-level INFO

# Более тщательный поиск гиперпараметров
app -m ml.network.train --search-iterations 15 --cv-folds 5 --log-level INFO

# Локальный smoke-прогон без MLflow, БД и без изменения champion
app -m ml.network.train \
  --search-iterations 1 --no-mlflow --no-db \
  --output-dir /tmp/network_train_demo --log-level INFO

# Другое число фолдов
app -m ml.network.train --search-iterations 1 --cv-folds 3 --log-level INFO
```

## 4.2. Test evaluation

Модуль: `app -m ml.network.evaluate_test`

| Флаг | Назначение |
|---|---|
| `--version VERSION` | Конкретный `model_version_id`; по умолчанию champion/latest |
| `--splits-dir PATH` | Папка сплитов; по умолчанию `data/network/splits` |
| `--output-dir PATH` | Куда писать `eval_<version>.json`; по умолчанию `ml/artifacts/network` |
| `--database-url URL` | PostgreSQL URL |
| `--target-fpr FLOAT` | Целевой FPR для отчёта; по умолчанию 0.01 |
| `--log-level LEVEL` | Уровень логов |

```bash
app -m ml.network.evaluate_test --log-level INFO
app -m ml.network.evaluate_test --version <model_version_id> --log-level INFO
app -m ml.network.evaluate_test --version <model_version_id> --target-fpr 0.01 --log-level INFO
```

## 4.3. Promote

Модуль: `app -m ml.network.promote`

| Флаг | Назначение |
|---|---|
| `--version VERSION` | Обязательный `model_version_id` |
| `--model-id ID` | По умолчанию `network_anomaly` |
| `--database-url URL` | PostgreSQL URL |
| `--mlflow-model-name NAME` | По умолчанию `network_anomaly` |
| `--log-level LEVEL` | Уровень логов |

```bash
app -m ml.network.promote --version <model_version_id> --log-level INFO
```

## 4.4. Batch prediction

Модуль: `app -m ml.network.batch_predict`

| Флаг | Назначение |
|---|---|
| `--database-url URL` | PostgreSQL URL |
| `--input PATH` | Parquet с признаками; по умолчанию `data/network/telecomts_chunks.parquet` |
| `--artifact-dir PATH` | Папка артефактов; по умолчанию `ml/artifacts/network` |
| `--chunk-size N` | Размер чанка; по умолчанию 1000 |
| `--limit N` | Обработать только первых N фрагментов |
| `--fragment-id ID` | Обработать один фрагмент |
| `--retry-run UUID` | Повторить failed-элементы запуска |
| `--force` | Пересчитать даже при совпадении версий |
| `--from-mlflow` | Загрузить champion из MLflow Registry |
| `--triggered-by VALUE` | Инициатор запуска; по умолчанию `batch` |
| `--log-level LEVEL` | Уровень логов |

```bash
# Обычный запуск (reuse совпавших фрагментов)
app -m ml.network.batch_predict --log-level INFO

# Один фрагмент
app -m ml.network.batch_predict --fragment-id <fragment_id> --log-level INFO

# Принудительный пересчёт одного фрагмента
app -m ml.network.batch_predict --fragment-id <fragment_id> --force --log-level INFO

# Ограниченная выборка
app -m ml.network.batch_predict --limit 10 --log-level INFO

# Другой размер чанка
app -m ml.network.batch_predict --chunk-size 500 --log-level INFO

# Загрузить champion из MLflow
app -m ml.network.batch_predict --from-mlflow --log-level INFO

# Повторить failed-элементы запуска
app -m ml.network.batch_predict --retry-run <run_uuid> --log-level INFO

# Другой инициатор
app -m ml.network.batch_predict --triggered-by scheduler --log-level INFO
```

---

# 5. MLflow CLI и API

```bash
# Список экспериментов
mlflow-cli experiments search

# Список запусков (1 = telco_churn, 2 = network_anomaly)
mlflow-cli runs list --experiment-id 1
mlflow-cli runs list --experiment-id 2

# Проверить alias champion / candidate в MLflow Registry
curl -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
curl -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
curl -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=candidate"
```

---

# 6. SQL и проверки БД

## 6.1. Запуск SQL-файлов

```bash
# Проверочный набор (customer + network)
docker compose exec -T postgres psql -U postgres -d telecom_intelligence -f /docker-entrypoint-initdb.d/03_checks.sql

# Инициализация схем и seed-данных вручную
docker compose exec -T postgres psql -U postgres -d telecom_intelligence -f /docker-entrypoint-initdb.d/01_schema.sql
docker compose exec -T postgres psql -U postgres -d telecom_intelligence -f /docker-entrypoint-initdb.d/02_seed.sql
```

Обычно `01_schema.sql` и `02_seed.sql` запускаются автоматически при старте
пустого volume или через `--create-db --init-db` у `etl.customers.run` / `etl.network.run`.

## 6.2. Customer: полезные запросы

```bash
# Количество строк в основных таблицах
dbq "SELECT 'core.customers' AS t, count(*) FROM core.customers UNION ALL SELECT 'core.service_instances', count(*) FROM core.service_instances UNION ALL SELECT 'analytics.customer_analytics', count(*) FROM analytics.customer_analytics UNION ALL SELECT 'analytics.customer_churn_features', count(*) FROM analytics.customer_churn_features UNION ALL SELECT 'ml.churn_predictions', count(*) FROM ml.churn_predictions UNION ALL SELECT 'ml.churn_prediction_history', count(*) FROM ml.churn_prediction_history ORDER BY 1;"

# Баланс target
dbq "SELECT target_churn, count(*) FROM analytics.customer_churn_features GROUP BY 1 ORDER BY 1;"

# Распределение риска
dbq "SELECT risk_level, count(*) FROM ml.churn_predictions GROUP BY 1 ORDER BY 1;"

# Топ клиентов по вероятности оттока
dbq "SELECT customer_id, churn_probability, risk_level, trigger_reason FROM ml.churn_predictions ORDER BY churn_probability DESC LIMIT 5;"

# Версии customer-модели
dbq "SELECT model_version_id, alias, is_active, feature_version, preprocessing_version, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='churn_model' ORDER BY created_when;"

# Запуски batch prediction
dbq "SELECT run_id::text, model_version_id, status, total_customers, processed, skipped, failed, triggered_by FROM ml.prediction_runs ORDER BY started_at;"
```

## 6.3. Network: полезные запросы

```bash
# Счётчики metadata и прогнозов
dbq "SELECT (SELECT count(*) FROM network.datasets) AS datasets, (SELECT count(*) FROM network.source_files) AS source_files, (SELECT count(*) FROM network.fragments) AS fragments, (SELECT count(*) FROM network.fragment_predictions) AS predictions, (SELECT count(*) FROM network.fragment_prediction_history) AS history, (SELECT count(*) FROM network.fragment_predictions WHERE is_anomaly) AS flagged;"

# Ровно 7 таблиц схемы network
dbq "SELECT table_name FROM information_schema.tables WHERE table_schema='network' ORDER BY 1;"

# Проверка, что запрещённых legacy-таблиц нет (должно быть 0 строк)
dbq "SELECT table_name FROM information_schema.tables WHERE table_schema='network' AND table_name IN ('kpis','anomaly_types','fragment_features','fragment_anomaly_labels','anomaly_affected_kpis','etl_issues');"

# Версии network-модели
dbq "SELECT model_version_id, alias, is_active, feature_schema_version, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"

# Запуски network batch prediction
dbq "SELECT run_id::text, model_version_id, status, total_fragments, processed, skipped, failed, triggered_by FROM network.prediction_runs ORDER BY started_at;"

# Топ фрагментов по anomaly_score
dbq "SELECT fragment_id, anomaly_score, is_anomaly, threshold, trigger_reason FROM network.fragment_predictions ORDER BY anomaly_score DESC LIMIT 5;"
```

## 6.4. Осторожно: очистка prediction-слоя

Использовать только если нужно заново показать первый полный прогон
batch prediction. Metadata, splits и модели не затрагиваются.

```bash
# Customer: удалить прогнозы, историю и запуски
dbq "TRUNCATE TABLE ml.prediction_run_items, ml.churn_prediction_history, ml.churn_predictions, ml.prediction_runs;"

# Network: удалить прогнозы, историю и запуски
dbq "TRUNCATE TABLE network.prediction_run_items, network.fragment_prediction_history, network.fragment_predictions, network.prediction_runs;"
```

После очистки:

```bash
app -m ml.customers.batch_predict --log-level INFO
app -m ml.network.batch_predict --log-level INFO
```

---

# 7. Тесты и notebooks

## 7.1. Проверка синтаксиса

```bash
app -m compileall -q etl ml
```

## 7.2. Network unit-тесты

```bash
app -m unittest discover -s tests -p "test_network_*.py" -v
```

Ожидается `Ran 21 tests ... OK`.

## 7.3. Все unit-тесты

```bash
app -m unittest discover -s tests -v
```

Примечание: старые `tests/test_model_registry.py` и `tests/test_model_tuning.py`
ссылаются на удалённые модули и могут падать; network-тесты запускаются
отдельно командой выше.

## 7.4. Notebooks

Список:

- `notebooks/customers/01_raw_eda.ipynb`
- `notebooks/customers/02_pricing_regression.ipynb`
- `notebooks/customers/03_ml_eda.ipynb`
- `notebooks/customers/04_model_training.ipynb`
- `notebooks/network/01_eda_network.ipynb`
- `notebooks/network/02_ml_eda.ipynb`
- `notebooks/network/03_model_training.ipynb`

Проверка выполнения network notebook 03:

```bash
app -c "import nbformat; from nbclient import NotebookClient; nb=nbformat.read('notebooks/network/03_model_training.ipynb', as_version=4); NotebookClient(nb, timeout=300, kernel_name='python3').execute(); print('notebook OK')"
```

---

# 8. Быстрые шпаргалки

## Customer: полный цикл с нуля

```bash
app -m etl.customers.run --create-db --init-db --full --log-level INFO
app -m ml.customers.split --log-level INFO
app -m ml.customers.train --log-level INFO
app -m ml.customers.batch_predict --log-level INFO
```

## Network: полный цикл с нуля

```bash
app -m ml.network.build_dataset
app -m ml.network.split --log-level INFO
app -m etl.network.run --create-db --init-db --full --log-level INFO
app -m ml.network.train --log-level INFO
app -m ml.network.evaluate_test --log-level INFO
app -m ml.network.promote --version <model_version_id> --log-level INFO
app -m ml.network.batch_predict --log-level INFO
```

## Проверка состояния одной командой

```bash
docker compose exec -T postgres psql -U postgres -d telecom_intelligence -f /docker-entrypoint-initdb.d/03_checks.sql
```
