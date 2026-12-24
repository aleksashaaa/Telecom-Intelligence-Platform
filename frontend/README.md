# Telecom Intelligence Platform — Frontend

## Stack

- React and TypeScript for the UI, with Ant Design components and Sass styles.
- React Router for navigation and Redux Toolkit for the application store.
- Axios for HTTP requests and TanStack Query for server state and polling.
- Vite for local development and builds. Nginx serves the production build in Docker.

## Run

```bash
npm install
cp .env.example .env
npm run dev
```

Dev server: `http://localhost:5173`. Requests to `/health` and `/api` are proxied
to `VITE_PROXY_TARGET` (`http://localhost:8000` by default).

## Prediction jobs

The dashboard has separate panels for customer churn and network anomalies.
Each panel sends a POST to `/api/v1/customers/prediction-jobs` or
`/api/v1/network/prediction-jobs`. A single prediction uses a customer or
fragment ID. A batch request explicitly sends `{"batch":true}`.

After the API returns `202 Accepted`, the panel saves the `job_id` in
`sessionStorage` for its domain. This lets polling resume after refreshing
the same tab. TanStack Query requests `/api/v1/prediction-jobs/{job_id}` every
three seconds while the job is queued or running. The panel displays the status,
completed item count when available, and any returned error. It stops
polling on success, partial success, failure, or a 404.

See the [backend README](../backend/README.md#prediction-job-lifecycle) for
how jobs reach the worker and where results are stored.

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
    dashboard/            # ui (DashboardPage + module.scss)
    etl/                  # ui
    models/               # ui
    network/              # ui (NetworkPage + module.scss)
    not-found/            # ui
  features/
    network-filters/      # ui (component + module.scss)
    network-window-detail/# ui (component + module.scss)
    prediction-job-panel/ # ui
    window-timeline/      # ui (component + module.scss)
  entities/
    dashboard/            # api, model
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

Each FSD slice exposes its public API via `index.ts`; segments are kept inside the slice.
CSS modules live next to their component in `ui/`; `styles/` is only for global/reused styles.
