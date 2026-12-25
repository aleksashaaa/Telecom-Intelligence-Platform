import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { PredictionDomain } from "@/entities/prediction-job";
import { apiClient } from "@/shared/api";
import { API_ENDPOINTS, UI_CONFIG } from "@/shared/config";

export interface ModelVersion {
  model_version_id: string;
  alias: string | null;
  is_active: boolean;
  mlflow_version: string | null;
  mlflow_run_id: string | null;
  feature_version: string;
  preprocessing_version: string | null;
  created_when: string;
  algorithm: string | null;
  validation_metrics: Record<string, number>;
}

export interface RegisteredModel {
  model_id: string;
  name: string;
  model_type: string;
  domain: PredictionDomain | null;
  versions: ModelVersion[];
}

export interface PredictionRun {
  run_id: string;
  model_version_id: string;
  started_at: string;
  status: string;
  total_inputs: number;
  processed: number;
  skipped: number;
  failed: number;
}

export function useModelsQuery() {
  return useQuery({
    queryKey: ["models"],
    queryFn: async () =>
      (await apiClient.get<RegisteredModel[]>(API_ENDPOINTS.models.catalog)).data,
  });
}

export function useModelQuery(modelId: string) {
  return useQuery({
    queryKey: ["models", modelId],
    queryFn: async () =>
      (await apiClient.get<RegisteredModel>(API_ENDPOINTS.models.detail(modelId))).data,
  });
}

export function usePromoteChampionMutation(modelId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (versionId: string) =>
      (await apiClient.put<RegisteredModel>(API_ENDPOINTS.models.champion(modelId), {
        model_version_id: versionId,
      })).data,
    onSuccess: () => client.invalidateQueries({ queryKey: ["models"] }),
  });
}

export interface PredictionRunFilters {
  status?: string;
  model_version_id?: string;
  sort_by?: PredictionRunSortField;
  sort_order?: RunSortDirection;
}

export type PredictionRunSortField =
  | "started_at"
  | "model_version_id"
  | "status"
  | "total_inputs"
  | "processed"
  | "skipped"
  | "failed";
export type RunSortDirection = "asc" | "desc";

export function usePredictionRunsQuery(
  domain: PredictionDomain,
  page: number,
  filters: PredictionRunFilters = {},
) {
  return useQuery({
    queryKey: ["prediction-runs", domain, page, filters],
    queryFn: async () =>
      (await apiClient.get<{ items: PredictionRun[]; total: number }>(
        API_ENDPOINTS.models.runs,
        {
          params: {
            domain,
            limit: UI_CONFIG.defaultPageSize,
            offset: (page - 1) * UI_CONFIG.defaultPageSize,
            ...filters,
          },
        },
      )).data,
  });
}
