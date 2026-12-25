import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";
import {
  API_ENDPOINTS,
  UI_CONFIG,
  type NetworkKpi,
} from "@/shared/config";

export interface NetworkSummary {
  fragments: number;
  predicted_fragments: number;
  anomalies: number;
}

export function useNetworkSummaryQuery() {
  return useQuery({
    queryKey: ["network-summary"],
    queryFn: async () =>
      (await apiClient.get<NetworkSummary>(API_ENDPOINTS.network.summary)).data,
  });
}

export interface SourceFileItem {
  file_path: string;
  scenario: string | null;
  split: string;
  n_windows: number;
  start_time: string | null;
  end_time: string | null;
}

export interface FragmentPrediction {
  model_version_id: string;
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

export interface FragmentSeriesCollection {
  fragment_id: string;
  timestamps: string[];
  series: Record<NetworkKpi, Array<number | null>>;
  ground_truth: {
    anomaly_exists: boolean;
    anomaly_type: string;
    duration_start: number | null;
    duration_end: number | null;
  };
}

export interface NetworkFragmentDetail {
  fragment: {
    fragment_id: string;
    file_path: string;
    chunk_index: number;
    start_time: string;
    end_time: string;
    sampling_rate_hz: number;
    num_timesteps: number;
    application: string | null;
    zone: string | null;
    mobility: string | null;
    congestion: string | null;
  };
  source_file: {
    file_path: string;
    scenario: string | null;
    split: string;
  };
  prediction: FragmentPrediction | null;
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

export function useNetworkFragmentDetailQuery(fragmentId?: string) {
  return useQuery({
    queryKey: ["network-fragment", fragmentId],
    enabled: Boolean(fragmentId),
    queryFn: async () =>
      (
        await apiClient.get<NetworkFragmentDetail>(
          API_ENDPOINTS.network.fragmentDetail(fragmentId!),
          { params: { limit: 1 } },
        )
      ).data,
  });
}

export function useNetworkFragmentSeriesQuery(
  fragmentId?: string,
  enabled = true,
) {
  return useQuery({
    queryKey: ["network-fragment-series", fragmentId],
    enabled: Boolean(fragmentId) && enabled,
    queryFn: async () =>
      (
        await apiClient.get<FragmentSeriesCollection>(
          API_ENDPOINTS.network.fragmentSeriesAll,
          { params: { fragment_id: fragmentId } },
        )
      ).data,
  });
}
