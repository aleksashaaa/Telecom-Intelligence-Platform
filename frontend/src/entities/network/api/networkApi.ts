import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";
import { API_ENDPOINTS, UI_CONFIG } from "@/shared/config";
import type { TimeSeriesPoint } from "@/shared/ui";

export interface SourceFileItem {
  file_path: string;
  scenario: string | null;
  split: string;
  n_windows: number;
  start_time: string | null;
  end_time: string | null;
}

export interface FragmentPrediction {
  anomaly_score: string;
  threshold: string;
  is_anomaly: boolean;
}

export interface FragmentWindowItem {
  fragment: {
    fragment_id: string;
    start_time: string;
    end_time: string;
  };
  prediction: FragmentPrediction | null;
}

export interface FragmentPage {
  items: FragmentWindowItem[];
  total: number;
}

export interface FragmentSeriesResponse {
  points: TimeSeriesPoint[];
}

export function useNetworkFilesQuery() {
  return useQuery({
    queryKey: ["network-files"],
    queryFn: async () =>
      (await apiClient.get<SourceFileItem[]>(API_ENDPOINTS.network.sourceFiles))
        .data,
  });
}

export function useNetworkFragmentsQuery(params: {
  filePath?: string;
  page: number;
  startTime?: string;
  endTime?: string;
  enabled: boolean;
}) {
  return useQuery({
    queryKey: [
      "network-windows",
      params.filePath,
      params.startTime,
      params.endTime,
      params.page,
    ],
    enabled: params.enabled,
    queryFn: async () =>
      (
        await apiClient.get<FragmentPage>(API_ENDPOINTS.network.fragments, {
          params: {
            file_path: params.filePath,
            limit: UI_CONFIG.defaultPageSize,
            offset: (params.page - 1) * UI_CONFIG.defaultPageSize,
            start_time: params.startTime,
            end_time: params.endTime,
          },
        })
      ).data,
  });
}

export function useNetworkSeriesQuery(
  fragmentId: string | undefined,
  kpi: string,
) {
  return useQuery({
    queryKey: ["network-series", fragmentId, kpi],
    enabled: Boolean(fragmentId),
    queryFn: async () =>
      (
        await apiClient.get<FragmentSeriesResponse>(
          API_ENDPOINTS.network.fragmentSeries,
          {
            params: { fragment_id: fragmentId, kpi },
          },
        )
      ).data,
  });
}

export function fetchFragmentDetail(fragmentId: string) {
  return apiClient
    .get<{ prediction: FragmentPrediction | null }>(
      API_ENDPOINTS.network.fragmentDetail(fragmentId),
    )
    .then((response) => response.data);
}
