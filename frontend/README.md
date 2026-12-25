# Telecom Intelligence Platform — Frontend

## Stack

- React and TypeScript for the UI, with Ant Design components and Sass styles.
- Apache ECharts for the dashboard risk chart and its hover tooltip.
- React Router for navigation and Redux Toolkit for the application store.
- Axios for HTTP requests and TanStack Query for server state and polling.
- Vite for local development and builds. Nginx serves the production build in Docker.

## Run

Run from `frontend/`:

```bash
npm ci
cp .env.example .env
npm run dev
```

Dev server: `http://localhost:5173`. Requests to `/health` and `/api` are proxied
to `VITE_PROXY_TARGET` (`http://localhost:8000` by default).

## Prediction jobs

The Models & Runs page has separate panels for customer churn and network anomalies.
Model and model-version detail pages also offer prediction controls; a network
window without a prediction can be analyzed from its detail page.
Each panel sends a POST to `/api/v1/customers/prediction-jobs` or
`/api/v1/network/prediction-jobs`. A single prediction uses a customer or
fragment ID. A batch request explicitly sends `{"batch":true}`.

After the API returns `202 Accepted`, the panel saves the `job_id` in
`sessionStorage`, scoped to the panel or network window. This lets polling
resume after refreshing the same tab. TanStack Query requests `/api/v1/prediction-jobs/{job_id}` every
three seconds while the job is queued or running. The panel displays the status,
completed item count when available, and any returned error. It stops
polling on success, partial success, failure, or a 404.

See the [backend README](../backend/README.md#prediction-job-lifecycle) for
how jobs reach the worker and where results are stored.

## Dashboard and network windows

The dashboard risk pie shows counts and percentages among customers with a
prediction; the number without a prediction is shown separately. The Network
page filters windows by source file and time range. Open a window for its latest
prediction and 16 numeric KPI series. These series come from the source
`chunked.jsonl` files through the network API.

## Customer and model tables

The customer list supports column filters and server-side sorting for contract,
tenure, risk, and churn probability. Prediction runs can be filtered by status
and model version, sorted by their table columns, and linked to the matching
model-version page. Each model version page shows its validation metrics and
can queue a single or batch prediction pinned to that exact version. Customer
and network prediction details link to the version and compare it with the
**current** champion. This badge may change after promotion; it does not record
whether the version was champion when the prediction was made.

## Structure

```text
src/
  app/
    model/                # Redux store, hooks, UI slice
    router/               # application router
    ui/                   # AppLayout + its CSS module
    App.tsx               # providers
  pages/
    customer-detail/      # ui
    customers/            # ui
    dashboard/            # dashboard page
    etl/                  # ui
    models/               # ui
    model-detail/         # model and version list
    model-version-detail/ # ui
    network-window/       # ui
    network/              # ui (NetworkPage + module.scss)
    not-found/            # ui
  features/
    customer-details/     # profile, prediction, billing and services
    customer-list/        # filters and customer table
    dashboard-summary/    # summary cards and risk chart
    etl-audit/            # batches and issues
    model-versions/       # model version table
    prediction-runs/      # prediction run table
    network-filters/      # ui (component + module.scss)
    network-window-detail/# ui (component + module.scss)
    prediction-job-panel/ # ui
    window-timeline/      # ui (component + module.scss)
  entities/
    customer/             # customer API and status tag
    dashboard/            # api, model
    etl/                  # ETL API
    model-registry/       # models, runs and version links
    health/               # api, ui
    network/              # api, ui
    prediction-job/       # api, model
  shared/
    api/                  # axios client and ApiError
    config/               # routes, API endpoints, UI config
    lib/                  # formatting helpers
    styles/               # global styles and Sass variables
    ui/                   # PageState, TimeSeriesChart + their CSS modules
```

Slices generally expose their public API via `index.ts`; some customer components
import directly from entity segments.
CSS modules live next to their component in `ui/`; `styles/` is only for global/reused styles.
