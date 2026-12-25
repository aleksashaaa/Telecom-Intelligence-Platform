import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";
import { API_ENDPOINTS } from "@/shared/config";

import type { DashboardSummary } from "../model/dashboard";

export function fetchDashboardSummary(): Promise<DashboardSummary> {
  return apiClient
    .get<DashboardSummary>(API_ENDPOINTS.dashboard.summary)
    .then((response) => response.data);
}

export function useDashboardSummaryQuery() {
  return useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
  });
}
