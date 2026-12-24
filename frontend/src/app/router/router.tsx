import { createBrowserRouter } from "react-router-dom";

import CustomerDetailPage from "@/pages/customer-detail";
import CustomersPage from "@/pages/customers";
import DashboardPage from "@/pages/dashboard";
import EtlPage from "@/pages/etl";
import ModelsPage from "@/pages/models";
import NetworkPage from "@/pages/network";
import NotFoundPage from "@/pages/not-found";
import { ROUTES } from "@/shared/config";

import { AppLayout } from "../ui/AppLayout";

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: ROUTES.dashboard, element: <DashboardPage /> },
      { path: ROUTES.customers, element: <CustomersPage /> },
      { path: ROUTES.network, element: <NetworkPage /> },
      { path: "/customers/:customerId", element: <CustomerDetailPage /> },
      { path: ROUTES.models, element: <ModelsPage /> },
      { path: ROUTES.etl, element: <EtlPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
