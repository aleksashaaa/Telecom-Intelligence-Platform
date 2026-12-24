# Демо через Docker Compose: customer + network + frontend

Всё поднимается и выполняется через `docker compose`.
После каждого шага проверяем результат в PostgreSQL, MLflow и (в начале/конце)
в браузере frontend.

Выполнять из корня проекта в PowerShell.

---

## 0. Подготовка и запуск всего стека

```powershell
Set-Location C:\Users\User\Telecom-Intelligence-Platform

# Если .env ещё нет — создаём из локального шаблона
if (-not (Test-Path .env)) {
    Copy-Item .env.local.example .env
}

# Собрать образы и запустить ВСЕ сервисы одной командой
docker compose up -d --build

# Статус контейнеров
docker compose ps
```

Сервисы:

| Сервис      | Назначение                                                | Порт на хосте |
| ----------- | --------------------------------------------------------- | ------------- |
| `frontend`  | React + Ant Design (nginx, проксирует `/api` и `/health`) | `5173`        |
| `backend`   | FastAPI (`/health`)                                       | `8000`        |
| `postgres`  | Основная БД приложения                                    | `5432`        |
| `mlflow`    | MLflow Tracking Server + Registry                         | `5000`        |
| `mlflow-db` | PostgreSQL для MLflow                                     | внутри сети   |
| `tools`     | Python-раннер для ETL/ML CLI (спит, команды через `exec`) | —             |

> `tools` специально запущен как idle-контейнер (`sleep infinity`): все
> Python-команды выполняются в нём через `docker compose exec -T tools ...`,
> а файлы проекта и артефакты видны на хосте через bind mount `.:/app`.

Удобные функции для текущего окна PowerShell (дальше используются в гайде):

```powershell
function dbq([string]$Sql) {
    docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c $Sql
}

function app {
    docker compose exec -T tools python @args
}

function mlflow-cli {
    docker compose exec -T tools python -m mlflow @args
}
```

Если не хотите функции, заменяйте вручную:

- `dbq "..."` -> `docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c "..."`
- `app -m etl.customers.run ...` -> `docker compose exec -T tools python -m etl.customers.run ...`
- `mlflow-cli runs list ...` -> `docker compose exec -T tools python -m mlflow runs list ...`

Проверка сервисов:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:5000/health
Invoke-RestMethod http://localhost:5173/health
```

Ожидается `status: ok` / `OK`. Frontend: откройте `http://localhost:5173` —
в хедере должен быть зелёный `API online`.

Проверка БД:

```powershell
dbq "SELECT current_database();"
```

Должно появиться:

```text
current_database
telecom_intelligence
```

Проверка MLflow:

```powershell
mlflow-cli experiments search
```

На чистом volume сначала будет только `Default`; эксперименты `telco_churn`
и `network_anomaly` появятся после обучения. Если volume уже использовался
раньше, появятся и они.

Полезные команды:

```powershell
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f mlflow
```

Остановка:

```powershell
# Контейнеры останавливаются, данные в volumes сохраняются
docker compose down

# Осторожно: удалить volumes БД и MLflow (полный сброс)
docker compose down -v
```

> Важно: `data/customer_raw`, `data/network`, `data/TelecomTS` должны лежать
> на хосте — контейнер `tools` видит их через `.:/app`. Если
> `data/network/telecomts_chunks.parquet` ещё нет, соберите его в шаге 8.

---

# A. Customer (churn)

## 1. Customer ETL dry-run

```powershell
app -m etl.customers.run --dry-run
```

Должно появиться:

```text
INFO dry-run outputs written to /app/data/processed
```

Проверка БД (данные не изменились):

```powershell
dbq "SELECT count(*) AS features FROM analytics.customer_churn_features;"
```

На чистой БД после первого `docker compose up` здесь будет `0`; если вы уже
загружали данные ранее — `7043`. Dry-run таблицы не меняет.

Проверка MLflow (dry-run не создаёт run; на чистом volume эксперимента ещё
может не быть — это нормально):

```powershell
mlflow-cli runs list --experiment-id 1
```

Если volume уже использовался, будет 3 customer-модели, например:

```text
churn_model-churn_model-20261220131012-5ed5ad
churn_model-churn_model-20261220121556-21ce27
churn_model-churn_model-20261220120311-eb943b
```

## 2. Customer ETL full

```powershell
app -m etl.customers.run --create-db --init-db --full
```

Должно появиться (номера и id будут новыми):

```text
INFO batch_id=<uuid>
INFO core rows: {... 'core.customers': 7043, 'core.service_instances': 31690 ...}
INFO analytics rows: {'analytics.customer_analytics': 7043, 'analytics.customer_churn_features': 7043}
INFO issue rows: <число, около 1050>
INFO change-log rows: 7043
```

Проверка БД:

```powershell
dbq "SELECT target_churn, count(*) FROM analytics.customer_churn_features GROUP BY 1 ORDER BY 1;"
dbq "SELECT status, count(*) FROM staging.import_batches GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

```text
target_churn | count
0            | 5174
1            | 1869
```

`staging.import_batches`: на чистом volume будет один `success` (1), если
запускали раньше — количество успешных batch'ей будет больше (например, 3).

Проверка MLflow (ETL не создаёт run, список не изменился):

```powershell
mlflow-cli runs list --experiment-id 1
```

## 3. Customer splits

```powershell
app -m ml.customers.split
```

Должно появиться:

```text
INFO loaded rows=7043 columns=...
INFO train: rows=4930, target={0: 3622, 1: 1308}, churn_share=0.2653
INFO validation: rows=1056, target={0: 776, 1: 280}, churn_share=0.2652
INFO test: rows=1057, target={0: 776, 1: 281}, churn_share=0.2658
```

Проверка БД (исходные признаки на месте):

```powershell
dbq "SELECT count(*) AS features FROM analytics.customer_churn_features;"
```

Должно появиться `7043`.

Проверка MLflow (сплиты не логируются в MLflow, run'ов по-прежнему столько
же, сколько было):

```powershell
mlflow-cli runs list --experiment-id 1
```

## 4. Customer training

```powershell
app -m ml.customers.train
```

Должно появиться (алгоритм и метрики могут отличаться):

```text
INFO logistic_regression best CV ROC-AUC: ...
INFO random_forest best CV ROC-AUC: ...
INFO hist_gradient_boosting best CV ROC-AUC: ...
INFO selected model: hist_gradient_boosting
INFO test metrics: {'roc_auc': 0.8994, 'average_precision': 0.7773, ...}
INFO registered MLflow model telco_churn version 4
INFO churn_model-<дата-время>-<id> registered as candidate
INFO saved model to /app/ml/artifacts/churn_model.pkl
INFO saved metadata to /app/ml/artifacts/churn_model.json
```

Проверка БД:

```powershell
dbq "SELECT model_version_id, alias, is_active, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='churn_model' ORDER BY created_when;"
```

Если до этого champion уже был, новая версия получит `candidate`, а старая
останется `champion` (как в примере ниже):

```text
model_version_id                       | alias     | is_active | mlflow_version | mlflow_run_id
churn_model-20261220131012-5ed5ad      | champion  | t         | 3              | 8f8793...
churn_model-<новая-версия>             | candidate | f         | 4              | <новый-run-id>
```

На чистом volume это первая модель — она сразу станет `champion`
(`no champion existed; ... promoted to champion`), и `promote` из шага 5
можно не делать или выполнить для неё же.

Проверка MLflow (появился новый run):

```powershell
mlflow-cli runs list --experiment-id 1
```

Проверка alias `champion` в MLflow:

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
```

Проверка alias `candidate` в MLflow:

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=candidate"
```

В ответе должно быть имя модели `telco_churn` и нужная версия.

## 5. Customer promote

Подставить id новой версии из шага 4:

```powershell
app -m ml.customers.promote --version churn_model-<новая-версия>
```

Должно появиться:

```text
INFO champion changed: churn_model-20261220131012-5ed5ad -> churn_model-<новая-версия>
```

Если на чистом volume модель уже стала champion, шаг можно пропустить.

Проверка БД (champion теперь новая версия, `is_active=true` только у неё):

```powershell
dbq "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='churn_model' ORDER BY created_when;"
```

Проверка MLflow (alias `champion` теперь указывает на новую версию):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
```

## 6. Customer batch prediction

Первый запуск после promote — модель новая, поэтому считаются все клиенты:

```powershell
app -m ml.customers.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 7043 customers, model churn_model-<новая-версия>
INFO run <uuid> finished: status=success processed=7043 skipped=0 failed=0
```

Второй запуск — данные и модель не менялись, срабатывает reuse:

```powershell
app -m ml.customers.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 7043 customers, model churn_model-<новая-версия>
INFO run <uuid> finished: status=success processed=0 skipped=7043 failed=0
```

Проверка БД:

```powershell
dbq "SELECT risk_level, count(*) FROM ml.churn_predictions GROUP BY 1 ORDER BY 1;"
dbq "SELECT run_id::text, status, processed, skipped, failed FROM ml.prediction_runs ORDER BY started_at DESC LIMIT 2;"
dbq "SELECT trigger_reason, count(*) FROM ml.churn_prediction_history GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- сумма `risk_level` = `7043`;
- последние 2 запуска: один `processed=7043`, второй `processed=0 skipped=7043`;
- в истории есть `initial` и `new_model_version`; skipped-клиенты в историю не
  пишутся.

Проверка MLflow (batch prediction не создаёт новый run):

```powershell
mlflow-cli runs list --experiment-id 1
```

## 7. (Опционально) Изменение клиента

> Меняет `tenure_months` одного клиента в БД.

```powershell
app -m etl.customers.run --simulate-change 0274-JKUJR
app -m etl.customers.run --incremental
app -m ml.customers.batch_predict --customer-id 0274-JKUJR
```

Должно появиться:

```text
INFO simulated update for 0274-JKUJR
INFO processed 0274-JKUJR (1 change rows)
INFO incremental batch_id=<uuid> status=success processed=1 failed=0
INFO run <uuid> finished: status=success processed=1 skipped=0 failed=0
```

Проверка БД:

```powershell
dbq "SELECT customer_id, trigger_reason, risk_level FROM ml.churn_predictions WHERE customer_id='0274-JKUJR';"
dbq "SELECT status, count(*) FROM core.data_change_log GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- у клиента `0274-JKUJR` `trigger_reason = data_changed`;
- в `core.data_change_log` строки `Pending` обработаны (`Processed`).

---

# B. Network (TelecomTS anomaly)

> Если в `data/network` ещё нет `telecomts_chunks.parquet` и `splits/`, сначала
> выполните:
>
> ```powershell
> app -m ml.network.build_dataset
> app -m ml.network.split
> ```
>
> Для `build_dataset` нужны исходные `chunked.jsonl` в `data/TelecomTS`.

## 8. Network dry-run

```powershell
app -m etl.network.run --dry-run
```

Должно появиться:

```text
INFO dry-run outputs written to /app/data/processed/network
```

Проверка БД (dry-run не пишет metadata; на чистом volume будет 0/0/0, если
уже загружали — 1/33/32000):

```powershell
dbq "SELECT (SELECT count(*) FROM network.datasets) AS datasets, (SELECT count(*) FROM network.source_files) AS source_files, (SELECT count(*) FROM network.fragments) AS fragments;"
```

Проверка MLflow (список experiment'ов не изменился):

```powershell
mlflow-cli experiments search
```

## 9. Network metadata full

```powershell
app -m etl.network.run --create-db --init-db --full
```

Должно появиться:

```text
INFO parquet shape: (32000, 204)
INFO table rows: {'network.datasets': 1, 'network.source_files': 33, 'network.fragments': 32000}
INFO loaded network metadata: {'network.datasets': 1, 'network.source_files': 33, 'network.fragments': 32000}
```

Проверка БД (ровно 7 таблиц схемы `network`):

```powershell
dbq "SELECT table_name FROM information_schema.tables WHERE table_schema='network' ORDER BY 1;"
```

Должно появиться:

```text
datasets
fragment_prediction_history
fragment_predictions
fragments
prediction_run_items
prediction_runs
source_files
```

Проверка запрещённых таблиц (должно быть 0 строк):

```powershell
dbq "SELECT table_name FROM information_schema.tables WHERE table_schema='network' AND table_name IN ('kpis','anomaly_types','fragment_features','fragment_anomaly_labels','anomaly_affected_kpis','etl_issues');"
```

Проверка счётчиков metadata:

```powershell
dbq "SELECT (SELECT count(*) FROM network.datasets) AS datasets, (SELECT count(*) FROM network.source_files) AS source_files, (SELECT count(*) FROM network.fragments) AS fragments;"
```

Должно появиться `1 | 33 | 32000`.

Проверка MLflow (ETL не создаёт run):

```powershell
mlflow-cli runs list --experiment-id 2
```

## 10. Network splits + проверка БД

```powershell
app -m ml.network.split --verify-db
```

Должно появиться:

```text
INFO train: 21665 rows, 23 files, 846 anomalies (3.90%)
INFO validation: 3782 rows, 5 files, 158 anomalies (4.18%)
INFO test: 6553 rows, 5 files, 231 anomalies (3.53%)
INFO database splits match parquet assignments (33 files)
```

`--verify-db` требует, чтобы metadata уже были загружены (шаг 9), поэтому
он идёт после `etl.network.run --full`.

Проверка БД по splits:

```powershell
dbq "SELECT split, count(*) FROM network.source_files GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

```text
split      | count
test       | 5
train      | 23
validation | 5
```

## 11. Network training с MLflow и БД

Быстрый вариант с одной итерацией поиска (~1 минута):

```powershell
app -m ml.network.train --search-iterations 1
```

Должно появиться:

```text
INFO selected model by validation PR-AUC: ...
INFO registered MLflow model network_anomaly version 2
INFO network_anomaly-<дата-время>-<id> registered as candidate
INFO saved model to /app/ml/artifacts/network/network_anomaly.pkl
INFO model network_anomaly-<дата-время>-<id> trained: algorithm=... threshold=... validation_pr_auc=...
```

Проверка БД:

```powershell
dbq "SELECT model_version_id, alias, is_active, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Если champion уже был — новая версия будет `candidate`, старая останется
`champion`; на чистом volume первая версия сразу станет `champion`.

Проверка MLflow (появился новый run в experiment 2):

```powershell
mlflow-cli runs list --experiment-id 2
```

Проверка alias `candidate` в MLflow:

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=candidate"
```

В ответе должно быть `"version": "2"` и `"run_id": "<run-id>"` (номер версии
зависит от того, сколько версий уже было в MLflow volume).

## 12. Network test evaluation

Подставить id новой версии:

```powershell
app -m ml.network.evaluate_test --version <новая-версия>
```

Должно появиться:

```text
INFO test evaluation for <новая-версия>: PR-AUC=... ROC-AUC=... threshold=... precision=... recall=... f1=... fpr=...
INFO wrote /app/ml/artifacts/network/eval_<новая-версия>.json
```

Проверка БД (`evaluate_test` не меняет alias):

```powershell
dbq "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Должно остаться: старая версия `champion`, новая `candidate`.

Проверка MLflow (новых run'ов нет, alias `candidate` не изменился):

```powershell
mlflow-cli runs list --experiment-id 2
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=candidate"
```

## 13. Network promote

```powershell
app -m ml.network.promote --version <новая-версия>
```

Должно появиться:

```text
INFO champion changed: network_anomaly-20261223153619-e1fb0e -> <новая-версия>
```

Проверка БД:

```powershell
dbq "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Проверка MLflow (alias `champion` указывает на новую версию):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

## 14. Network batch prediction

Первый запуск после promote — считается весь parquet:

```powershell
app -m ml.network.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 32000 fragments, model <новая-версия>, schema network-v1
INFO run <uuid> finished: status=success processed=32000 skipped=0 failed=0
```

Второй запуск — reuse:

```powershell
app -m ml.network.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 32000 fragments, model <новая-версия>, schema network-v1
INFO run <uuid> finished: status=success processed=0 skipped=32000 failed=0
```

Проверка БД:

```powershell
dbq "SELECT count(*) AS predictions FROM network.fragment_predictions;"
dbq "SELECT model_version_id, count(*) FROM network.fragment_prediction_history GROUP BY 1 ORDER BY 1;"
dbq "SELECT run_id::text, status, processed, skipped, failed FROM network.prediction_runs ORDER BY started_at DESC LIMIT 2;"
dbq "SELECT is_anomaly, count(*) FROM network.fragment_predictions GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- `predictions = 32000`;
- в истории 32000 строк для новой версии;
- последние 2 запуска: `processed=32000 skipped=0` и `processed=0 skipped=32000`;
- `is_anomaly = true/false` в сумме дают 32000.

Проверка MLflow (batch prediction не создаёт run'ов, alias не меняется):

```powershell
mlflow-cli runs list --experiment-id 2
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

---

## 15. Финальные SQL-проверки

```powershell
docker compose exec -T postgres psql -U postgres -d telecom_intelligence -f /docker-entrypoint-initdb.d/03_checks.sql
```

Должно появиться:

- все секции `(must be empty)` заканчиваются `(0 rows)`;
- ошибок ссылочной целостности нет.

---

## 16. Финальная проверка MLflow и frontend

```powershell
Invoke-RestMethod http://localhost:5000/health

mlflow-cli experiments search
mlflow-cli runs list --experiment-id 1
mlflow-cli runs list --experiment-id 2

curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

Должно появиться:

- MLflow health = `OK`;
- experiment'ы `telco_churn` и `network_anomaly`;
- в каждом experiment есть run'ы, созданные обучением;
- alias `champion` в MLflow совпадает с `alias='champion'` в `ml.model_versions`.

Frontend:

- открыть `http://localhost:5173`;
- в хедере зелёный `API online` (frontend ходит в `/health` через nginx на
  `backend:8000`);
- страницы Dashboard / Customers / Models & Runs / ETL & Data Quality
  открываются, неизвестный путь показывает страницу 404.

---

## 17. (Опционально) Тесты

```powershell
app -m compileall -q etl ml
app -m unittest discover -s tests -p "test_network_*.py" -v
```

Должно появиться:

```text
Ran 21 tests in ...s

OK
```

---

## 18. Шпаргалка: всё одной серией (чистый volume)

```powershell
docker compose down -v          # осторожно: удаляет volumes БД и MLflow
docker compose up -d --build

function dbq([string]$Sql) { docker compose exec -T postgres psql -U postgres -d telecom_intelligence -c $Sql }
function app { docker compose exec -T tools python @args }

# Customer
app -m etl.customers.run --create-db --init-db --full
app -m ml.customers.split
app -m ml.customers.train
app -m ml.customers.batch_predict

# Network (если parquet/splits ещё не собраны)
app -m ml.network.build_dataset
app -m ml.network.split
app -m etl.network.run --create-db --init-db --full
app -m ml.network.train --search-iterations 1
app -m ml.network.batch_predict

# Проверки
dbq "SELECT count(*) FROM analytics.customer_churn_features;"
dbq "SELECT count(*) FROM network.fragment_predictions;"
```
