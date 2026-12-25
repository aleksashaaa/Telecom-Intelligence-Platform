import { lazy } from "react";

export const CustomerDetailPage = lazy(() => import("@/pages/customer-detail"));
export const CustomersPage = lazy(() => import("@/pages/customers"));
export const DashboardPage = lazy(() => import("@/pages/dashboard"));
export const EtlPage = lazy(() => import("@/pages/etl"));
export const ModelsPage = lazy(() => import("@/pages/models"));
export const ModelDetailPage = lazy(() => import("@/pages/model-detail"));
export const ModelVersionDetailPage = lazy(
  () => import("@/pages/model-version-detail"),
);
export const NetworkPage = lazy(() => import("@/pages/network"));
export const NetworkWindowPage = lazy(() => import("@/pages/network-window"));
export const NotFoundPage = lazy(() => import("@/pages/not-found"));
