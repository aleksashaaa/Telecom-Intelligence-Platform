import { createBrowserRouter } from "react-router-dom";

import CustomerDetailPage from "@/pages/CustomerDetailPage";
import CustomersPage from "@/pages/CustomersPage";
import DashboardPage from "@/pages/DashboardPage";
import EtlPage from "@/pages/EtlPage";
import ModelsPage from "@/pages/ModelsPage";
import NotFoundPage from "@/pages/NotFoundPage";
import { ROUTES } from "@/shared/config";

import { AppLayout } from "./AppLayout";

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: ROUTES.dashboard, element: <DashboardPage /> },
      { path: ROUTES.customers, element: <CustomersPage /> },
      { path: "/customers/:customerId", element: <CustomerDetailPage /> },
      { path: ROUTES.models, element: <ModelsPage /> },
      { path: ROUTES.etl, element: <EtlPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
