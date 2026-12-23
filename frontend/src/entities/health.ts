import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";

export interface HealthResponse {
  status: string;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiClient
    .get<HealthResponse>("/health")
    .then((response) => response.data);
}

export function useHealthQuery() {
  return useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
    refetchInterval: 30_000,
  });
}
