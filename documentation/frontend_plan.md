# Frontend — план разработки

Статус: **каркас и Docker-сборка готовы (`http://localhost:5173`, `API online` работает), далее — подключение страниц к API v1**.

## 1. Что уже сделано

- Приложение `frontend/` инициализировано на **React + TypeScript + Vite**, UI — **Ant Design v5** (`antd`, `@ant-design/icons`), **TanStack Query**, **Redux Toolkit**, **axios**, **react-router-dom**, **SCSS-модули**.
- Настроена production-сборка в `frontend/Dockerfile` (`node:22-alpine` -> `nginx:alpine`) и сервис `frontend` в `docker-compose.yml` на порту `5173`.
- В `frontend/nginx.conf` настроено проксирование `/api/` и `/health` на `http://backend:8000` (и SPA fallback на `index.html`).
- Реализован рабочий каркас в `frontend/src/`:
  - `shared/`: `api.ts` (`apiClient` + нормализация `ApiError {detail, code}`), `config.ts` (`ROUTES`, `env`), `PageState.tsx`, `global.scss`, `variables.scss`.
  - `app/`: `App.tsx` (Redux `Provider`, `QueryClientProvider`, AntD `ConfigProvider`), `router.tsx`, `store.ts`, `uiSlice.ts`, `hooks.ts`, `AppLayout.tsx` (collapsible `Sider` + `Header` с `HealthTag`).
  - `entities/health.ts` + `entities/HealthTag.tsx`: живой запрос `GET /health` с отображением `API online` / `API offline`.
  - `pages/`: заготовки `DashboardPage`, `CustomersPage`, `CustomerDetailPage`, `ModelsPage`, `EtlPage`, `NotFoundPage`.

## 2. Цели и ограничения

- По мере реализации эндпоинтов в `backend/app/api/v1/` (см. [backend_plan.md](backend_plan.md)) заменить заглушки в `pages/` на реальные данные из PostgreSQL.
- Добавить раздел **Network** (`/network`) — поскольку Network ETL, ML (`network_anomaly`) и таблицы `network.*` уже реализованы.
- Аутентификации, RBAC, кластеризации и автотестов нет.
- На текущем этапе интерфейс **read-only** (только просмотр данных, моделей, запусков и качества данных).

## 3. Структура папок (фактическая + дальнейшее развитие)

Фактическая структура `frontend/src/` использует упрощённый FSD без лишней вложенности:

```text
frontend/
  Dockerfile                      # готово (node:22-alpine -> nginx:alpine)
  nginx.conf                      # готово (/api/ и /health -> backend:8000)
  package.json
  vite.config.ts                  # dev-proxy /api и /health -> VITE_PROXY_TARGET
  src/
    main.tsx
    app/                          # готово
      App.tsx
      AppLayout.tsx               # добавить пункт меню Network
      AppLayout.module.scss
      hooks.ts
      router.tsx                  # добавить /network
      store.ts
      uiSlice.ts
    pages/                        # каркас готов; наполнить UI и данными
      DashboardPage.tsx
      CustomersPage.tsx
      CustomerDetailPage.tsx
      ModelsPage.tsx
      EtlPage.tsx
      NetworkPage.tsx             # добавить для network.*
      NotFoundPage.tsx
    features/                     # добавить фильтры с синхронизацией в URL
      customerFilters.tsx         # useSearchParams: search, status, contract_type, risk_level
      networkFilters.tsx          # useSearchParams: split, is_anomaly, anomaly_type, search
    entities/                     # по аналогии с entities/health.ts + HealthTag.tsx
      health.ts                   # готово
      HealthTag.tsx               # готово
      customers.ts                # типы + API + TanStack Query хуки
      RiskTag.tsx
      models.ts                   # модели (churn_model, network_anomaly), версии, prediction-runs
      etl.ts                      # import_batches + etl_issues
      network.ts                  # summary, fragments, fragment detail, network prediction-runs
    shared/                       # готово
      api.ts
      config.ts                   # добавить ROUTES.network
      PageState.tsx
      PageState.module.scss
      global.scss
      variables.scss
      format.ts                   # добавить хелперы форматирования дат/процентов/валюты
```

## 4. Архитектура данных

- **TanStack Query**: все запросы через `apiClient` (`shared/api.ts`), query-ключи и хуки (`useQuery`) живут в `entities/*.ts` (`staleTime: 30_000`, `retry: 1`, `refetchOnWindowFocus: false`).
- **URL-фильтры**: параметры пагинации (`limit`/`offset` или `page`/`pageSize`) и фильтры таблиц хранятся в `useSearchParams` (`features/*`), чтобы ссылка сохраняла состояние.
- **Redux Toolkit**: только клиентское состояние UI (`sidebarCollapsed`, `theme` в `app/uiSlice.ts`). Серверные данные в Redux не дублируются.
- **Ошибки**: `apiClient` уже преобразует ответы `{detail, code}` в `ApiError`; страницы используют `PageState` для loading / error (с Retry) / empty.

## 5. Экраны и интеграция с API v1

### Dashboard (`/`)
- Источник: `GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/churn-risk`.
- Верхние `Statistic`-карточки:
  - всего клиентов и доля High risk;
  - последний customer `prediction_run` и последний ETL batch;
  - всего network-фрагментов и найденных аномалий (`is_anomaly = true`).
- Блоки распределений (`Progress` / компактные `Table`) по `risk_level`, `status`, `contract_type`.

### Customers (`/customers`) и Customer Detail (`/customers/:customerId`)
- Источник: `GET /api/v1/customers`, `GET /api/v1/customers/{customer_id}`, `GET /api/v1/customers/{customer_id}/predictions`.
- Таблица с server-side пагинацией и фильтрами (`customer_id`, `status`, `contract_type`, `risk_level`), колонки: `customer_id`, `status`, `contract_type`, `internet_service_type`, `tenure_months`, `monthly_charge`, `churn_probability`, `risk_level` (`RiskTag`).
- Карточка клиента: `Descriptions` (профиль, локация, услуги, billing, аналитика), текущий прогноз, таблица истории прогнозов (`predicted_at DESC`). При `404` — `Result status="404"`.

### Models & Runs (`/models`)
- Источник: `GET /api/v1/models`, `GET /api/v1/models/{model_id}`, `GET /api/v1/prediction-runs`, `GET /api/v1/network/prediction-runs`.
- Карточки обеих моделей (`churn_model` и `network_anomaly`) с текущим `champion`, таблицей версий (`ml.model_versions`: `alias`, `is_active`, `mlflow_version`, `mlflow_run_id`) и ссылкой на MLflow UI (`http://localhost:5000`).
- Таблицы запусков `prediction_runs` (Customer и Network) с просмотром деталей/ошибок.

### ETL & Data Quality (`/etl`)
- Источник: `GET /api/v1/etl/batches`, `GET /api/v1/etl/issues`.
- Вкладки `Batches` (`staging.import_batches`) и `Issues` (`staging.etl_issues`) с фильтрацией по `batch_id` и `issue_type`.

### Network (`/network`)
- Источник: `GET /api/v1/network/summary`, `GET /api/v1/network/fragments`, `GET /api/v1/network/fragments/{fragment_id}`.
- Сводка по датасету `TelecomTS` (всего фрагментов, аномалии, разбивка по `split` и `anomaly_type`).
- Таблица фрагментов с фильтрами (`split`, `is_anomaly`, `anomaly_type`, поиск по `fragment_id`) и Drawer/модалкой с историей прогнозов по выбранному фрагменту.

## 6. Порядок дальнейших работ

1. ~~Инициализировать Vite + React + TS + AntD + TanStack Query + Redux Toolkit + SCSS.~~ **(Готово)**
2. ~~Создать `shared/`, `app/`, `AppLayout`, `entities/health.ts`, `HealthTag` и заглушки страниц.~~ **(Готово)**
3. ~~Настроить `frontend/Dockerfile`, `frontend/nginx.conf` и сервис `frontend` в `docker-compose.yml`.~~ **(Готово)**
4. Добавить `shared/format.ts`, `ROUTES.network` и пункт меню `Network` в `AppLayout.tsx`.
5. По мере появления эндпоинтов в `backend`:
   - подключить `DashboardPage` (`/api/v1/dashboard/*`);
   - подключить `CustomersPage` и `CustomerDetailPage` (`/api/v1/customers/*`);
   - подключить `ModelsPage` (`/api/v1/models/*`, `/api/v1/prediction-runs`);
   - подключить `EtlPage` (`/api/v1/etl/*`);
   - реализовать `NetworkPage` (`/api/v1/network/*`).
6. Проверка после изменений: `npm run build` и пересборка контейнера `docker compose up -d --build frontend`.
