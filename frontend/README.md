# Telecom Intelligence Platform — Frontend

React + TypeScript + Vite + Ant Design + TanStack Query + Redux Toolkit.

## Run

```bash
npm install
cp .env.example .env
npm run dev
```

Dev server: `http://localhost:5173`. Requests to `/health` and `/api` are proxied
to `VITE_PROXY_TARGET` (`http://localhost:8000` by default).

## Structure

```text
src/
  app/       # providers, router, store, layout
  pages/     # route-level pages
  features/  # user interactions (added with API endpoints)
  entities/  # API hooks and domain UI (health for now)
  shared/    # axios client, config, styles, common UI
```
