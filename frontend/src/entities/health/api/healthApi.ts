import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";
import { API_ENDPOINTS, UI_CONFIG } from "@/shared/config";

export interface HealthResponse {
  status: string;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiClient
    .get<HealthResponse>(API_ENDPOINTS.health)
    .then((response) => response.data);
}

export function useHealthQuery() {
  return useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
    refetchInterval: UI_CONFIG.healthPollIntervalMs,
  });
}
