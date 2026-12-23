# 🚀 Quickstart Guide

Гайд по запуску и работе с Telecom Intelligence Platform.

---

## 📋 Оглавление

- [Prerequisite](#prerequisite)
- [Быстрый старт](#быстрый-старт)
- [Сервисы и порты](#сервисы-и-порты)
- [Как потрогать каждый сервис](#как-потрогать-каждый-сервис)
- [Структура проекта](#структура-проекта)
- [Полезные команды](#полезные-команды)

---

## Prerequisite

Убедитесь, что установлены:

- **Docker** >= 20.10
- **Docker Compose** >= 2.0
- **Python** >= 3.11 (для локальной разработки)
- **Node.js** >= 18 (для фронтенда)
- **Git**

---

## Быстрый старт

### 1️⃣ Клонируйте репозиторий

```bash
git clone https://github.com/aleksashaaa/Telecom-Intelligence-Platform.git
cd Telecom-Intelligence-Platform
```

### 2️⃣ Настройте переменные окружения

**Для локальной разработки (рекомендуется):**

```bash
cp .env.local.example .env
```

**Для production или кастомной настройки:**

```bash
cp .env.example .env
# Отредактируйте .env под свои нужды
```

Локальная конфигурация `.env.local.example` уже готова к использованию - просто скопируйте и запускайте!

### 3️⃣ Запустите инфраструктуру через Docker Compose

```bash
docker compose up -d
```

Это запустит:

- **Backend API** на порту `8000`
- **MLflow Server** на порту `5000`
- **PostgreSQL (основная БД)** на порту `5432`
- **PostgreSQL (для MLflow)** внутри Docker сети

### 4️⃣ (Опционально) Запустите фронтенд локально

```bash
cd frontend
npm install
npm run dev
```

Фронтенд будет доступен на `http://localhost:5173`

---

## 🌐 Сервисы и порты

| Сервис                  | Порт   | URL                         | Описание                        |
| ----------------------- | ------ | --------------------------- | ------------------------------- |
| **Backend API**         | `8000` | http://localhost:8000       | FastAPI REST API                |
| **API Docs (Swagger)**  | `8000` | http://localhost:8000/docs  | Интерактивная документация API  |
| **API Docs (ReDoc)**    | `8000` | http://localhost:8000/redoc | Альтернативная документация API |
| **MLflow UI**           | `5000` | http://localhost:5000       | MLflow Tracking Server UI       |
| **Frontend (dev)**      | `5173` | http://localhost:5173       | React + Vite dev server         |
| **PostgreSQL (Main)**   | `5432` | `localhost:5432`            | Основная БД приложения          |
| **PostgreSQL (MLflow)** | внутри | `mlflow-db:5432`            | БД для MLflow (только Docker)   |

---

## 🧪 Как потрогать каждый сервис

### 1. Backend API

#### Health Check

```bash
curl http://localhost:8000/health
```

**Ожидаемый ответ:**

```json
{
  "status": "ok"
}
```

#### Swagger UI

Откройте в браузере: http://localhost:8000/docs

Здесь можно:

- Посмотреть все доступные эндпоинты
- Протестировать API прямо из браузера
- Посмотреть схемы запросов/ответов

#### ReDoc

Альтернативная документация: http://localhost:8000/redoc

---

### 2. MLflow Tracking Server

Откройте в браузере: http://localhost:5000

**Что здесь можно сделать:**

- Просмотреть эксперименты ML моделей
- Сравнить метрики разных запусков
- Посмотреть параметры обученных моделей
- Скачать артефакты (сохраненные модели)

#### Запуск тренировки модели churn prediction

```bash
# Сначала запустите ETL pipeline для подготовки данных
python -m etl.customers.run

# Затем обучите модель
python -m ml.customers.train
```

После выполнения зайдите в MLflow UI и увидите новый эксперимент с метриками.

---

### 3. Frontend (React + Vite)

Откройте в браузере: http://localhost:5173

**Текущие страницы:**

- **Dashboard** - главная страница с общей статистикой
- **Customers** - управление клиентами
- **Predictions** - прогнозы оттока клиентов
- **Network** - мониторинг сети

> **Примечание:** Фронтенд пока в разработке, не все функции реализованы.

---

### 4. PostgreSQL - Main Application Database

Подключиться к основной БД приложения:

```bash
psql -U postgres -d telecom_intelligence -h localhost -p 5432
# password: postgres
```

Или через Docker:

```bash
docker compose exec postgres psql -U postgres -d telecom_intelligence
```

Любой PostgreSQL клиент:

- **Host:** `localhost`
- **Port:** `5432`
- **User:** `postgres`
- **Password:** `postgres`
- **Database:** `telecom_intelligence`

**Первый запуск:** БД инициализируется SQL скриптами из `sql/`:

- `01_schema.sql` - создание таблиц
- `02_seed.sql` - тестовые данные
- `03_checks.sql` - проверки консистентности

### 5. PostgreSQL (MLflow Backend)

Если нужно подключиться к БД MLflow (внутри Docker сети):

```bash
docker compose exec mlflow-db psql -U mlflow -d mlflow
```

---

## 📂 Структура проекта

```
Telecom-Intelligence-Platform/
├── backend/              # FastAPI backend
│   ├── Dockerfile
│   ├── main.py          # Entrypoint
│   └── __init__.py
│
├── frontend/            # React + TypeScript frontend
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.ts
│
├── ml/                  # ML pipelines
│   ├── Dockerfile       # MLflow server
│   ├── customers/       # Churn prediction
│   ├── network/         # Network anomaly detection
│   ├── shared/          # Shared ML utilities
│   └── artifacts/       # Trained models (gitignored)
│
├── etl/                 # ETL pipelines
│   ├── customers/       # Customer data ETL
│   ├── network/         # Network data ETL
│   └── shared/          # Shared ETL utilities
│
├── data/                # Data storage (gitignored)
│   ├── customer_raw/    # Raw customer data
│   ├── processed/       # Processed data
│   └── TelecomTS/       # Network time series
│
├── notebooks/           # Jupyter notebooks для EDA
│   ├── customers/
│   └── network/
│
├── sql/                 # SQL scripts
│   ├── 01_schema.sql
│   ├── 02_seed.sql
│   └── 03_checks.sql
│
├── documentation/       # Документация
│
├── docker-compose.yml   # Orchestration
├── requirements.txt     # Python dependencies
├── .env.example         # Environment variables template
└── README.md
```

---

## 🛠️ Полезные команды

### Docker Compose

```bash
# Запустить все сервисы
docker compose up -d

# Посмотреть логи
docker compose logs -f

# Логи конкретного сервиса
docker compose logs -f backend
docker compose logs -f mlflow

# Остановить все сервисы
docker compose down

# Остановить и удалить volumes (БД будет очищена!)
docker compose down -v

# Пересобрать образы
docker compose build

# Пересобрать и запустить
docker compose up -d --build
```

### Backend (локальная разработка)

```bash
# Установить зависимости
pip install -r requirements.txt

# Запустить dev server с hot reload
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# Запустить с логами
uvicorn backend.main:app --reload --log-level debug
```

### Frontend (локальная разработка)

```bash
cd frontend

# Установить зависимости
npm install

# Запустить dev server
npm run dev

# Линтинг
npm run lint

# Сборка для production
npm run build

# Preview production build
npm run preview
```

### ML Pipeline

```bash
# (Убедитесь, что docker compose up -d уже запущен)

# Сухой запуск - только CSV файлы (без БД)
python -m etl.customers.run --dry-run

# Полная загрузка в БД (требует postgres сервис)
# Сначала инициализируем схему:
python -m etl.customers.run --create-db --init-db --full

# Затем обучаем модель churn prediction
python -m ml.customers.train

# Batch prediction
python -m ml.customers.batch_predict

# Создание splits для обучения
python -m ml.customers.split

# Промоут модели в production (registry)
python -m ml.customers.promote --model-name churn_model --version 1
```

### Работа с данными

```bash
# Скачать датасет TelecomTS (если нужно)
# (должен быть скрипт для загрузки из Hugging Face)

# Проверить структуру обработанных данных
ls -lh data/processed/

# Посмотреть summary ETL
cat data/processed/etl_summary.json
```

---

## 🔥 Troubleshooting

### Проблема: "CHANGE_ME" в DATABASE_URL

**Решение:**

```bash
# Используйте готовую локальную конфигурацию
cp .env.local.example .env
```

### Проблема: PostgreSQL не запускается

**Решение:**

```bash
# Проверьте статус контейнера
docker compose ps postgres

# Посмотрите логи
docker compose logs postgres

# Пересоздайте БД (осторожно - удалит все данные!)
docker compose down -v postgres
docker compose up -d postgres
```

### Проблема: Backend не запускается

**Решение:**

```bash
# Проверьте логи
docker compose logs backend

# Убедитесь, что порт 8000 не занят
lsof -i :8000

# Пересоберите образ
docker compose build backend
docker compose up -d backend
```

### Проблема: MLflow не подключается к БД

**Решение:**

```bash
# Проверьте статус БД
docker compose ps mlflow-db

# Проверьте health check
docker compose exec mlflow-db pg_isready -U mlflow

# Пересоздайте БД
docker compose down -v
docker compose up -d
```

### Проблема: Frontend не подключается к Backend

**Решение:**

1. Убедитесь, что backend запущен: `curl http://localhost:8000/health`
2. Проверьте CORS настройки в `.env`:
   ```
   CORS_ORIGINS=http://localhost:5173
   ```
3. Перезапустите backend:
   ```bash
   docker compose restart backend
   ```

### Проблема: Не хватает места на диске

**Решение:**

```bash
# Очистите неиспользуемые Docker ресурсы
docker system prune -a --volumes

# Удалите старые images
docker image prune -a
```

---

## 📚 Дополнительная документация

- [Backend Plan](documentation/backend_plan.md)
- [Frontend Plan](documentation/frontend_plan.md)
- [Customers Architecture](documentation/customers_architecture.md)
- [Network ETL Plan](documentation/network_etl_plan.md)
- [Network ML Plan](documentation/network_ml_plan.md)

---

## 🤝 Contributing

1. Создайте feature branch: `git checkout -b feature/my-feature`
2. Сделайте изменения и commit
3. Push и создайте Pull Request

---

## 📧 Контакты

- **Telegram:** @aleksashaaa
- **Email:** maksimsarsekeev@gmail.com

---

**Удачи! 🚀**
