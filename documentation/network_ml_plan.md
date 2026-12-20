# Network ML — план реализации

План ML-части для TelecomTS: что делать первым, в каком порядке и с какими
контрактами. Основа — [`network_erd.md`](network_erd.md) и
[`network_etl_plan.md`](network_etl_plan.md).

Статус: **план, код ещё не написан**.

## 1. Текущее состояние

Готово:

- `ml/network/build_dataset.py` — 32 000 окон × 187 признаков в
  `data/network/telecomts_chunks.parquet`;
- `ml/network/create_splits.py` — файловый split
  `data/network/splits/{train,validation,test}.parquet`
  (23 / 5 / 5 файлов; 0.039 / 0.042 / 0.035 positive rate);
- `notebooks/network/01_eda_network.ipynb` — EDA исходных данных;
- `notebooks/network/02_ml_eda.ipynb` — EDA train-split: 187 признаков,
  дисбаланс классов, метаданные исключены из `X`, нужен grouped CV.

Чего ещё нет для полноценного ML-контура:

- SQL-схемы `network.*` и загрузчика `etl/network` (см. `network_etl_plan.md`);
- `ml/network/config.py`, `cv.py`, `split.py`, `train.py`, `evaluate_test.py`,
  `promote.py`, `batch_predict.py`;
- ноутбука по обучению/сравнению моделей.

Контракты, имена и константы задаём с нуля под текущую структуру проекта:
`etl/shared`, `ml/shared`, `etl/network` и `network_erd.md`.

## 2. Что первее: ETL, ML-код или ноутбук?

Как устроен customer ML:

```text
etl/customers/run.py
  -> core.* + analytics.customer_churn_features
  -> ml/customers/split.py (читает analytics.customer_churn_features из PostgreSQL)
  -> data/processed/splits/*.parquet
  -> ml/customers/train.py (читает готовые splits)
  -> ml/customers/batch_predict.py (снова читает analytics.customer_churn_features)
```

То есть `train.py` напрямую не вызывает ETL, но реально опирается на его
результат: splits построены из feature-таблицы ETL, а контракт признаков
(`FEATURE_COLUMNS_AFTER_EDA`) импортируется из `etl/customers/config.py`.
`batch_predict.py` читает таблицу признаков из БД напрямую.

Для network нужен такой же контур: ML должен опираться на ETL, а не жить
отдельно от него. Рекомендуемый порядок:

```text
1. Network ETL          sql/01_schema.sql + sql/02_seed.sql + etl/network/*
2. ML contract + CV     ml/network/config.py + ml/network/cv.py
3. Split из ETL/БД      ml/network/split.py (или рефакторинг create_splits.py)
4. Production ML        train.py, evaluate_test.py, promote.py
5. Ноутбук              notebooks/network/03_model_training.ipynb
6. Batch prediction     ml/network/batch_predict.py + network.* prediction tables
```

Почему так:

- **Сначала ETL**: он создаёт `network.datasets`, `network.source_files` (со
  split), `network.fragments`, `network.fragment_features`,
  `network.fragment_anomaly_labels`, `network.anomaly_affected_kpis` — единый
  источник данных и контракт признаков в `etl/network/config.py`.
- **`build_dataset.py` и `create_splits.py` уже готовы** и дают вход для ETL:
  parquet с 187 признаками и файловые splits, которые ETL записывает в
  `network.source_files.split`. Это не отдельная ветка ML, а подготовительный
  шаг перед загрузкой в БД.
- **`ml/network/split.py`** (или рефакторинг `create_splits.py` в CLI без
  side-effect при импорте) по умолчанию читает `network.fragment_features` +
  `network.fragment_anomaly_labels` из БД, а с `--input` — parquet; пишет те же
  файловые splits. Это аналог `ml/customers/split.py`.
- **`ml/network/config.py`** импортирует контракт признаков из
  `etl/network/config.py` — как `ml/customers/config.py`/`train.py` опираются на
  `etl/customers/config.py`.
- **Ноутбук не должен идти первым**: если начать с ноутбука, логика
  CV/метрик/порога окажется в `.ipynb` и будет дублироваться в `train.py`.
  Сначала выносим контракт и переиспользуемые функции, затем ноутбук вызывает
  их и показывает графики/таблицы.
- **Быстрый эксперимент на уже готовых parquet-splits допустим** как временный
  шаг, но после появления ETL результат нужно прогнать по тем же splits/таблицам
  `network.*`, чтобы не закрепить два разных источника истины.

Источником истины для модели должен быть `ml/network/train.py`, а ноутбук —
его визуальным зеркалом, как `notebooks/customers/04_model_training.ipynb` для
`ml/customers/train.py`.

## 3. Общий контракт данных и признаков

Чтобы ML и ETL не разъехались, контракт должен быть один:

- канонические данные/признаки — в `etl/network/config.py` (создаётся первым в
  рамках ETL, без загрузчика): `DATASET_ID`, `FEATURE_SCHEMA_VERSION`,
  `FEATURE_COLUMNS` (187), `NON_FEATURE_COLUMNS` (17), `TARGET_COLUMN`,
  `WINDOW_KEY`, `SPLITS_DIR`, `RAW_SOURCE_ROOT`;
- `ml/network/config.py` импортирует/реэкспортирует контракт и добавляет
  модельные константы: `MODEL_ID`, `MODEL_NAME`, `MLFLOW_MODEL_NAME`,
  `MLFLOW_EXPERIMENT`, `ARTIFACT_DIR`, `PREPROCESSING_VERSION`, `RANDOM_STATE`,
  `N_FOLDS`, `TARGET_FPR`, `SEARCH_ITERATIONS`.

Рекомендуемые значения (согласовать с ERD/ETL):

- `MODEL_ID = "network_anomaly"` (согласовано с ERD);
- `MODEL_NAME = "TelecomTS Network Anomaly Model"`;
- `MLFLOW_MODEL_NAME = "network_anomaly"`, `MLFLOW_EXPERIMENT = "network_anomaly"`;
- `FEATURE_SCHEMA_VERSION = "network-v1"`;
- `PREPROCESSING_VERSION = "sklearn-pipeline-v1"`;
- `TARGET_COLUMN = "anomaly_exists"`, `WINDOW_KEY = "fragment_id"`;
- `ARTIFACT_DIR = ml/artifacts/network`;
- `SPLITS_DIR = data/network/splits`.

`NON_FEATURE_COLUMNS` — ровно 17 колонок:
`fragment_id`, `file`, `scenario`, `chunk`, `start_time`, `end_time`,
`application`, `zone`, `mobility`, `congestion`, `anomaly_exists`,
`anomaly_type`, `duration_start`, `duration_end`, `duration_len`,
`n_affected_kpis`, `affected_kpis`.

`FEATURE_COLUMNS` — 187 колонок: всё, что не входит в `NON_FEATURE_COLUMNS`.
Проверяется в коде и тестах: `len(NON_FEATURE_COLUMNS) == 17`,
`len(FEATURE_COLUMNS) == 187`, набор колонок parquet совпадает с контрактом.

## 4. `ml/network/config.py`

Содержит:

- пути к splits и артефактам;
- `MODEL_ID`, `MODEL_NAME`, `MLFLOW_MODEL_NAME`, `MLFLOW_EXPERIMENT`;
- `FEATURE_SCHEMA_VERSION`, `PREPROCESSING_VERSION`;
- `TARGET_COLUMN`, `WINDOW_KEY`, `NON_FEATURE_COLUMNS`, `FEATURE_COLUMNS`;
- `RANDOM_STATE = 42`;
- CV-параметры: `N_FOLDS = 5`, `MIN_FOLD_POSITIVES`, `TARGET_FPR = 0.01`;
  при необходимости `SEARCH_ITERATIONS`, `SEARCH_CV_SPLITS`;
- `THRESHOLD_METRIC` / правило выбора порога (см. §6).

## 5. `ml/network/cv.py`

Задача: не допустить утечку из-за перекрывающихся окон (~75%) и сохранить
воспроизводимость.

Функции:

1. `check_time_overlap(frame, split_col)`:
   - парсит `start_time`/`end_time` в nanoseconds;
   - проверяет, что окна с разными значениями `split_col` не пересекаются по
     времени (особенно внутри одного `file`);
   - используется для проверки train/validation/test и фолдов CV;
   - при нарушении — `ValueError` с file/split в сообщении.
2. `build_grouped_folds(train_frame, n_splits=5, seed=42)`:
   - возвращает `(folds, metadata)`, где `folds` — список
     `(train_positions, val_positions)`, `metadata` содержит `total_windows`,
     `total_positives`, `purged_windows`, `fold_stats`;
   - **рекомендуемая реализация**: grouped CV по `file` — все окна одного файла
     целиком попадают в один fold; распределение файлов по фолдам
     детерминированное, с балансировкой positive-окон (учитывать файлы с
     аномалиями отдельно от нормальных);
   - альтернатива, если нужна именно time-block CV: резать каждый файл на
     временные блоки, назначать блоки в фолды и удалять (purge) окна на
     границах блоков, чьи интервалы пересекаются; это сложнее и требует
     отдельных тестов, поэтому в MVP рекомендую whole-file groups;
   - не использовать обычный `StratifiedKFold` по строкам — соседние
     перекрывающиеся окна одного файла окажутся в train и validation;
   - проверить, что в каждом fold есть положительные окна и что пересечений
     между train/val нет.

## 6. `ml/network/train.py`

Flow:

1. Прочитать `train.parquet` и `validation.parquet` из `SPLITS_DIR` (test не
   читать).
2. Валидировать контракт:
   - одинаковые колонки, `204` колонки, `187` признаков;
   - `fragment_id` уникален, нет пересечений train/validation;
   - нет NaN/inf в признаках;
   - target бинарный;
   - `check_time_overlap` для train+validation.
3. Кандидаты моделей (sklearn, без новых зависимостей):
   - `LogisticRegression` (median impute + StandardScaler, `class_weight`);
   - `RandomForestClassifier` (median impute, `class_weight='balanced_subsample'`);
   - `HistGradientBoostingClassifier` (median impute, early stopping).
     При желании добавить `DummyClassifier`/константный baseline для сравнения;
     новый boosting-пакет (LightGBM/XGBoost) не добавлять без отдельного решения.
4. Подбор гиперпараметров: `RandomizedSearchCV` с `cv=folds` из
   `build_grouped_folds`, `scoring` включает `average_precision` и
   `roc_auc`; `refit` по `average_precision` (PR-AUC — основной метрика из-за
   дисбаланса 3.9%). Число итераций — разумное для 32k×187, не оставлять
   тестовое `3`.
5. Сравнить модели на validation:
   - primary: `average_precision` (PR-AUC);
   - secondary: `roc_auc`, `recall`, `precision`, `f1` при выбранном пороге;
   - `recall_at_target_fpr` (FPR ≤ `TARGET_FPR`, напр. 0.01);
   - confusion matrix при пороге.
6. Выбрать лучшую модель по validation PR-AUC.
7. Выбрать threshold на validation: максимизировать recall при
   `FPR <= TARGET_FPR`; если допустимых порогов нет — детерминированный
   fallback (например, threshold, максимизирующий F1) с записью в metadata,
   почему сработал fallback.
8. Зафиксировать итоговый pipeline: обучить выбранную конфигурацию на
   train+validation, threshold оставить выбранным на validation (записать это
   ограничение в metadata; альтернатива — out-of-fold threshold на train, если
   validation-порог окажется нестабильным).
9. Сохранить артефакты:
   - `ml/artifacts/network/network_anomaly.pkl` и `.json` — latest;
   - `ml/artifacts/network/versions/<model_version_id>.pkl` и `.json`.
10. Metadata JSON:
    - `model_id`, `model_version_id`, `algorithm`;
    - `feature_list` (187 имён), `feature_schema_version`;
    - `preprocessing_version`, `threshold`, `target_fpr`;
    - `random_state`, `n_folds`, `search_iterations`, `best_params`;
    - `cv_metrics`, `validation_metrics`, `validation_confusion_matrix`;
    - `train_rows`, `validation_rows`, `trained_at`;
    - `mlflow_run_id`, `mlflow_version`, путь к артефакту.
11. MLflow + PostgreSQL registry:
    - MLflow логирует параметры, CV/validation метрики, `feature_schema.json`,
      `tuning_results.json`, модель;
    - PostgreSQL: `ensure_model` (создаёт строку `ml.models` с
      `model_id='network_anomaly'`), `upsert_model_version` с
      `feature_list` (187), `feature_version='network-v1'`,
      `preprocessing_version`; alias `champion`, если champion ещё нет, иначе
      `candidate`;
    - использовать `ml.shared.mlflow` и `ml.shared.sync_registry`, не
      дублировать SQL.
12. CLI-флаги: `--splits-dir`, `--output-dir`, `--database-url`,
    `--no-mlflow`, `--no-db`, `--log-level`, при необходимости
    `--search-iterations` и `--cv-folds` для быстрых прогонов.

Важно: `train.py` не должен использовать `test.parquet` ни для выбора модели,
ни для выбора порога.

## 7. `ml/network/evaluate_test.py`

Отдельный одноразовый аудит на test:

- загружает выбранный `model_version_id` (или champion/latest) из артефакта;
- читает `test.parquet` только здесь;
- считает PR-AUC, ROC-AUC, precision/recall/F1 при сохранённом threshold,
  confusion matrix, recall при `TARGET_FPR`;
- дополнительно разбивка recall/precision по `anomaly_type` (только анализ,
  не для выбора модели);
- пишет JSON-отчёт `ml/artifacts/network/eval_<version>.json`;
- не меняет alias/champion.

## 8. `ml/network/promote.py`

Копия паттерна `ml/customers/promote.py`:

- `--version <model_version_id>`, `--model-id` (по умолчанию `network_anomaly`),
  `--mlflow-model-name`, `--database-url`;
- транзакционно переключает `champion`/`candidate` в PostgreSQL и MLflow через
  `set_alias`/`set_mlflow_alias`, с rollback MLflow alias при ошибке.

## 9. Ноутбук `notebooks/network/03_model_training.ipynb`

Делать после стабилизации `config.py`, `cv.py`, `train.py`. Ноутбук не
содержит собственной реализации CV/метрик — импортирует функции из
`ml.network`.

Содержание:

1. Загрузка train/validation, проверка контракта (187 признаков, 17
   non-feature, дубликаты, NaN/inf).
2. Статистика фолдов `build_grouped_folds`: размеры, positives,
   purged windows, число файлов.
3. Сравнение кандидатов (LR / RF / HistGB) с grouped CV: таблица PR-AUC,
   ROC-AUC, recall@FPR, времени обучения.
4. PR- и ROC-кривые на validation, выбор порога при `FPR <= TARGET_FPR`,
   график recall/FPR от threshold.
5. Confusion matrix и метрики при выбранном threshold.
6. Разбивка ошибок по `anomaly_type` (аналитика, не feature).
7. Проверка утечек: список исключённых колонок, отсутствие `scenario`/`file`
   в `X`.
8. Ссылка на `python -m ml.network.train` / `evaluate_test` / `promote` и
   MLflow-метаданные; ноутбук не должен быть единственным способом получить
   модель.

## 10. `ml/network/batch_predict.py` (после ETL и обучения)

Не входит в первый этап, но фиксируем контракт:

- читает `network.fragment_features` (или parquet на переходный период) по
  `feature_list` champion-версии;
- скорит окна, пишет `network.fragment_predictions`,
  `network.fragment_prediction_history`, `network.prediction_runs`,
  `network.prediction_run_items`;
- reuse-правило: сравнение `(model_version_id, feature_schema_version,
preprocessing_version)` + `trigger_reason`;
- `threshold` берётся из metadata модели;
- `--retry-run` для failed items по аналогии с customer.

## 11. Проверки и критерии готовности

После шагов 1–4:

- добавить тесты на контракт `config.py` и grouped CV и прогнать `pytest`
  (17 metadata-колонок, 187 признаков, 5 фолдов, отсутствие overlap);
- `python -m compileall ml/network`;
- `python -m ml.network.train --no-mlflow --no-db` — создаёт `.pkl`/`.json`,
  логирует метрики, runtime приемлемый;
- `python -m ml.network.train --database-url ... --no-mlflow` — создаёт
  `ml.models`/`ml.model_versions`, ставит `candidate`/`champion`;
- `python -m ml.network.evaluate_test --version <id>` — отчёт по test;
- ноутбук `03_model_training.ipynb` исполняется end-to-end на splits;
- ручная проверка утечек: `feature_list` не содержит `file`, `scenario`,
  `anomaly_*`, `duration_*`, `n_affected_kpis`, `affected_kpis`, timestamps.

После шага 6:

- `python -m ml.network.batch_predict` заполняет `network.fragment_predictions`
  и run-таблицы; повторный запуск без изменений всё `skipped`;
- `sql/03_checks.sql` не показывает сирот/дублей.

## 12. Порядок реализации по шагам

1. Network ETL: `sql/01_schema.sql`, `sql/02_seed.sql`, `sql/03_checks.sql`,
   `etl/network/config.py`, `pipeline.py`, `load.py`, `run.py` — по
   `network_etl_plan.md`.
2. `ml/network/config.py` (импортирует контракт из `etl/network/config.py`) +
   `ml/network/cv.py`; покрыть тестами контракт и фолды, прогнать `pytest`.
3. `ml/network/split.py` (или рефакторинг `create_splits.py`): чтение
   `network.fragment_features`/`labels` из БД по умолчанию, `--input` parquet,
   запись splits.
4. `ml/network/train.py` + `evaluate_test.py` + `promote.py`; проверить
   прогон без MLflow/БД, затем с registry.
5. `notebooks/network/03_model_training.ipynb` — визуальное зеркало train/eval.
6. `ml/network/batch_predict.py` и prediction-таблицы.
7. Обновить `ml/network/README.md`, root `README.md`,
   `documentation/network_erd.md` (статус реализации).

## 13. Решения, которые нужно подтвердить

1. **Где хранить feature-контракт**: в `etl/network/config.py` и импортировать
   в ML (как у customer; рекомендую) vs только в `ml/network/config.py`.
2. **Схема CV**: whole-file grouped folds (рекомендую — проще и без утечек) vs
   time-block folds с purge границ внутри файлов.
3. **Где оценивать test**: отдельный `evaluate_test.py` (рекомендую, строгая
   дисциплина) vs внутри `train.py` после refit (как у customer).
4. **Порог**: фиксировать на validation до refit на train+validation
   (рекомендую для простоты) vs выбирать через out-of-fold предсказания на
   train.
