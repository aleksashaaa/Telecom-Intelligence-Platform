# Простое демо: customer + network

Все команды — простые `python -m ...`, `psql` и `python -m mlflow ...`.
После каждого шага проверяем результат в PostgreSQL и в MLflow.

Выполнять из корня проекта в PowerShell.

---

## 0. Подготовка

```powershell
Set-Location C:\Users\User\Telecom-Intelligence-Platform

$psql = "C:\Program Files\PostgreSQL\16\bin\psql.exe"
$db = (Select-String -Path .env -Pattern '^DATABASE_URL=').Line -replace '^DATABASE_URL=','' -replace '\+psycopg2',''
$env:MLFLOW_TRACKING_URI = "http://localhost:5000"

docker compose up -d
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT current_database();"
```

Должно появиться:

```text
current_database
telecom-intelligence-platform
```

Проверка MLflow:

```powershell
Invoke-RestMethod http://localhost:5000/health
python -m mlflow experiments search
```

Должно появиться:

```text
OK

Experiment Id    Name
0                Default
1                telco_churn
2                network_anomaly
```

---

# A. Customer (churn)

## 1. Customer ETL dry-run

```powershell
python -m etl.customers.run --dry-run
```

Должно появиться:

```text
INFO dry-run outputs written to ...\data\processed
```

Проверка БД (данные не изменились):

```powershell
& $psql -d $db -c "SELECT count(*) AS features FROM analytics.customer_churn_features;"
```

Должно появиться:

```text
features
7043
```

Проверка MLflow (dry-run не создаёт run):

```powershell
python -m mlflow runs list --experiment-id 1
```

Должно появиться 3 run'а customer-модели, например:

```text
churn_model-churn_model-20261220131012-5ed5ad
churn_model-churn_model-20261220121556-21ce27
churn_model-churn_model-20261220120311-eb943b
```

## 2. Customer ETL full

```powershell
python -m etl.customers.run --full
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
& $psql -d $db -c "SELECT target_churn, count(*) FROM analytics.customer_churn_features GROUP BY 1 ORDER BY 1;"

& $psql -d $db -c "SELECT status, count(*) FROM staging.import_batches GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

```text
target_churn | count
0            | 5174
1            | 1869

status  | count
success | 3
```

Проверка MLflow (ETL не создаёт run, список не изменился):

```powershell
python -m mlflow runs list --experiment-id 1
```

Должно остаться 3 customer-run'а.

## 3. Customer splits

```powershell
python -m ml.customers.split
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
& $psql -d $db -c "SELECT count(*) AS features FROM analytics.customer_churn_features;"
```

Должно появиться `7043`.

Проверка MLflow (сплиты не логируются в MLflow, run'ов по-прежнему 3):

```powershell
python -m mlflow runs list --experiment-id 1
```

## 4. Customer training

```powershell
python -m ml.customers.train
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
INFO saved model to ...\ml\artifacts\churn_model.pkl
INFO saved metadata to ...\ml\artifacts\churn_model.json
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT model_version_id, alias, is_active, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='churn_model' ORDER BY created_when;"
```

Должно появиться 4 версии:

```text
model_version_id                       | alias     | is_active | mlflow_version | mlflow_run_id
churn_model-20261220131012-5ed5ad      | champion  | t         | 3              | 8f8793...
churn_model-<новая-версия>             | candidate | f         | 4              | <новый-run-id>
```

Проверка MLflow (появился 4-й run):

```powershell
python -m mlflow runs list --experiment-id 1
```

Проверка alias `champion` в MLflow (пока остаётся версия 3):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
```

В ответе должно быть:

```json
"name": "telco_churn",
"version": "3"
```

Проверка alias `candidate` в MLflow (новая версия 4):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=candidate"
```

В ответе должно быть `"version": "4"`.

## 5. Customer promote

Подставить id новой версии из шага 4:

```powershell
python -m ml.customers.promote --version churn_model-<новая-версия>
```

Должно появиться:

```text
INFO champion changed: churn_model-20261220131012-5ed5ad -> churn_model-<новая-версия>
```

Проверка БД (champion теперь новая версия, `is_active=true` только у неё):

```powershell
& $psql -d $db -c "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='churn_model' ORDER BY created_when;"
```

Проверка MLflow (alias `champion` теперь указывает на новую версию):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
```

В ответе должно быть `"version": "4"`.

## 6. Customer batch prediction

Первый запуск после promote — модель новая, поэтому считаются все клиенты:

```powershell
python -m ml.customers.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 7043 customers, model churn_model-<новая-версия>
INFO run <uuid> finished: status=success processed=7043 skipped=0 failed=0
```

Второй запуск — данные и модель не менялись, срабатывает reuse:

```powershell
python -m ml.customers.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 7043 customers, model churn_model-<новая-версия>
INFO run <uuid> finished: status=success processed=0 skipped=7043 failed=0
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT risk_level, count(*) FROM ml.churn_predictions GROUP BY 1 ORDER BY 1;"

& $psql -d $db -c "SELECT run_id::text, status, processed, skipped, failed FROM ml.prediction_runs ORDER BY started_at DESC LIMIT 2;"

& $psql -d $db -c "SELECT trigger_reason, count(*) FROM ml.churn_prediction_history GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- сумма `risk_level` = `7043`;
- последние 2 запуска: один `processed=7043`, второй `processed=0 skipped=7043`;
- в истории есть `initial` и `new_model_version`; skipped-клиенты в историю не пишутся, они видны в `ml.prediction_runs` и `ml.prediction_run_items`.

Проверка MLflow (batch prediction не создаёт новый run, список run'ов не изменился):

```powershell
python -m mlflow runs list --experiment-id 1
```

## 7. (Опционально) Изменение клиента

> Меняет `tenure_months` одного клиента в БД.

```powershell
python -m etl.customers.run --simulate-change 0274-JKUJR
python -m etl.customers.run --incremental
python -m ml.customers.batch_predict --customer-id 0274-JKUJR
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
& $psql -d $db -c "SELECT customer_id, trigger_reason, risk_level FROM ml.churn_predictions WHERE customer_id='0274-JKUJR';"

& $psql -d $db -c "SELECT status, count(*) FROM core.data_change_log GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- у клиента `0274-JKUJR` `trigger_reason = data_changed`;
- в `core.data_change_log` строки `Pending` обработаны (`Processed`).

Проверка MLflow (новых run'ов нет):

```powershell
python -m mlflow runs list --experiment-id 1
```

---

# B. Network (TelecomTS anomaly)

## 8. Network dry-run

```powershell
python -m etl.network.run --dry-run
```

Должно появиться:

```text
INFO dry-run outputs written to ...\data\processed\network
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT (SELECT count(*) FROM network.datasets) AS datasets, (SELECT count(*) FROM network.source_files) AS source_files, (SELECT count(*) FROM network.fragments) AS fragments;"
```

Должно появиться:

```text
datasets | source_files | fragments
1        | 33           | 32000
```

Проверка MLflow (список experiment'ов не изменился):

```powershell
python -m mlflow experiments search
```

## 9. Network splits + проверка БД

```powershell
python -m ml.network.split --verify-db
```

Должно появиться:

```text
INFO train: 21665 rows, 23 files, 846 anomalies (3.90%)
INFO validation: 3782 rows, 5 files, 158 anomalies (4.18%)
INFO test: 6553 rows, 5 files, 231 anomalies (3.53%)
INFO database splits match parquet assignments (33 files)
```

Проверка БД по splits:

```powershell
& $psql -d $db -c "SELECT split, count(*) FROM network.source_files GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

```text
split      | count
test       | 5
train      | 23
validation | 5
```

Проверка MLflow (run'ов network пока столько же, сколько было):

```powershell
python -m mlflow runs list --experiment-id 2
```

## 10. Network metadata full

```powershell
python -m etl.network.run --full
```

Должно появиться:

```text
INFO parquet shape: (32000, 204)
INFO table rows: {'network.datasets': 1, 'network.source_files': 33, 'network.fragments': 32000}
INFO loaded network metadata: {'network.datasets': 1, 'network.source_files': 33, 'network.fragments': 32000}
```

Проверка БД (ровно 7 таблиц схемы `network`):

```powershell
& $psql -d $db -c "SELECT table_name FROM information_schema.tables WHERE table_schema='network' ORDER BY 1;"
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
& $psql -d $db -c "SELECT table_name FROM information_schema.tables WHERE table_schema='network' AND table_name IN ('kpis','anomaly_types','fragment_features','fragment_anomaly_labels','anomaly_affected_kpis','etl_issues');"
```

Проверка MLflow (ETL не создаёт run):

```powershell
python -m mlflow runs list --experiment-id 2
```

## 11. Network training с MLflow и БД

Быстрый вариант с одной итерацией поиска (~1 минута):

```powershell
python -m ml.network.train --search-iterations 1
```

Должно появиться:

```text
INFO selected model by validation PR-AUC: ...
INFO registered MLflow model network_anomaly version 2
INFO network_anomaly-<дата-время>-<id> registered as candidate
INFO saved model to ...\ml\artifacts\network\network_anomaly.pkl
INFO model network_anomaly-<дата-время>-<id> trained: algorithm=... threshold=... validation_pr_auc=...
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT model_version_id, alias, is_active, mlflow_version, mlflow_run_id FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Должно появиться 2 версии:

```text
network_anomaly-20261223153619-e1fb0e | champion  | t | NULL | NULL
network_anomaly-<новая-версия>        | candidate | f | 2    | <run-id>
```

Проверка MLflow (появился новый run в experiment 2):

```powershell
python -m mlflow runs list --experiment-id 2
```

Проверка alias `candidate` в MLflow:

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=candidate"
```

В ответе должно быть `"version": "2"` и `"run_id": "<run-id>"`.

## 12. Network test evaluation

Подставить id новой версии:

```powershell
python -m ml.network.evaluate_test --version <новая-версия>
```

Должно появиться:

```text
INFO test evaluation for <новая-версия>: PR-AUC=... ROC-AUC=... threshold=... precision=... recall=... f1=... fpr=...
INFO wrote ...\ml\artifacts\network\eval_<новая-версия>.json
```

Проверка БД (evaluate_test не меняет alias):

```powershell
& $psql -d $db -c "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Должно остаться: старая версия `champion`, новая `candidate`.

Проверка MLflow (новых run'ов нет, alias `candidate` всё ещё версия 2):

```powershell
python -m mlflow runs list --experiment-id 2
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=candidate"
```

## 13. Network promote

```powershell
python -m ml.network.promote --version <новая-версия>
```

Должно появиться:

```text
INFO champion changed: network_anomaly-20261223153619-e1fb0e -> <новая-версия>
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT model_version_id, alias, is_active, mlflow_version FROM ml.model_versions WHERE model_id='network_anomaly' ORDER BY created_when;"
```

Должно появиться:

```text
network_anomaly-20261223153619-e1fb0e | NULL     | f | NULL
network_anomaly-<новая-версия>        | champion | t | 2
```

Проверка MLflow (alias `champion` указывает на новую версию):

```powershell
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

В ответе должно быть `"version": "2"`.

## 14. Network batch prediction

Первый запуск после promote — считается весь parquet:

```powershell
python -m ml.network.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 32000 fragments, model <новая-версия>, schema network-v1
INFO run <uuid> finished: status=success processed=32000 skipped=0 failed=0
```

Второй запуск — reuse:

```powershell
python -m ml.network.batch_predict
```

Должно появиться:

```text
INFO prediction run <uuid>: 32000 fragments, model <новая-версия>, schema network-v1
INFO run <uuid> finished: status=success processed=0 skipped=32000 failed=0
```

Проверка БД:

```powershell
& $psql -d $db -c "SELECT count(*) AS predictions FROM network.fragment_predictions;"

& $psql -d $db -c "SELECT model_version_id, count(*) FROM network.fragment_prediction_history GROUP BY 1 ORDER BY 1;"

& $psql -d $db -c "SELECT run_id::text, status, processed, skipped, failed FROM network.prediction_runs ORDER BY started_at DESC LIMIT 2;"

& $psql -d $db -c "SELECT is_anomaly, count(*) FROM network.fragment_predictions GROUP BY 1 ORDER BY 1;"
```

Должно появиться:

- `predictions = 32000`;
- в истории 32000 строк для новой версии;
- последние 2 запуска: `processed=32000 skipped=0` и `processed=0 skipped=32000`;
- `is_anomaly = true/false` в сумме дают 32000.

Проверка MLflow (batch prediction не создаёт run'ов, alias не меняется):

```powershell
python -m mlflow runs list --experiment-id 2
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

---

## 15. Финальные SQL-проверки

```powershell
& $psql -d $db -f sql/03_checks.sql
```

Должно появиться:

- все секции `(must be empty)` заканчиваются `(0 rows)`;
- ошибок ссылочной целостности нет.

## 16. Финальная проверка MLflow

```powershell
Invoke-RestMethod http://localhost:5000/health

python -m mlflow experiments search

python -m mlflow runs list --experiment-id 1
python -m mlflow runs list --experiment-id 2

curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=telco_churn&alias=champion"
curl.exe -s "http://localhost:5000/api/2.0/mlflow/registered-models/alias?name=network_anomaly&alias=champion"
```

Должно появиться:

- MLflow health = `OK`;
- experiment'ы `telco_churn` и `network_anomaly`;
- в каждом experiment есть run'ы, созданные обучением;
- alias `champion` в MLflow совпадает с `alias='champion'` в `ml.model_versions`.

---

## 17. (Опционально) Тесты

```powershell
python -m compileall -q etl ml
python -m unittest discover -s tests -p "test_network_*.py" -v
```

Должно появиться:

```text
Ran 21 tests in ...s

OK
```
