import { createBrowserRouter } from "react-router-dom";

import {
  CustomerDetailPage,
  CustomersPage,
  DashboardPage,
  EtlPage,
  ModelDetailPage,
  ModelVersionDetailPage,
  ModelsPage,
  NetworkPage,
  NetworkWindowPage,
  NotFoundPage,
} from "./lazyPages";
import { ROUTES } from "@/shared/config";

import { AppLayout } from "../ui/AppLayout";

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: ROUTES.dashboard, element: <DashboardPage /> },
      { path: ROUTES.customers, element: <CustomersPage /> },
      { path: ROUTES.networkWindow, element: <NetworkWindowPage /> },
      { path: ROUTES.network, element: <NetworkPage /> },
      { path: "/customers/:customerId", element: <CustomerDetailPage /> },
      { path: ROUTES.models, element: <ModelsPage /> },
      {
        path: "/models/:modelId/versions/:versionId",
        element: <ModelVersionDetailPage />,
      },
      { path: "/models/:modelId", element: <ModelDetailPage /> },
      { path: ROUTES.etl, element: <EtlPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
