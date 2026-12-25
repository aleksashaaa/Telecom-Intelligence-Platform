import { useMutation, useQuery } from "@tanstack/react-query";

import { ApiError, apiClient } from "@/shared/api";
import { API_ENDPOINTS, UI_CONFIG } from "@/shared/config";

import {
  isJobActive,
  type PredictionDomain,
  type PredictionJob,
} from "../model/predictionJob";

export function usePredictionJobQuery(jobId: string | null | undefined) {
  return useQuery({
    queryKey: ["prediction-job", jobId],
    queryFn: async () =>
      (
        await apiClient.get<PredictionJob>(
          API_ENDPOINTS.predictionJobs.detail(jobId!),
        )
      ).data,
    enabled: Boolean(jobId),
    retry: false,
    refetchInterval: (query) => {
      if (
        query.state.error instanceof ApiError &&
        query.state.error.status === 404
      ) {
        return false;
      }
      return isJobActive(query.state.data)
        ? UI_CONFIG.jobPollIntervalMs
        : false;
    },
  });
}

export function useStartPredictionJobMutation(
  domain: PredictionDomain,
  onSuccess?: (job: PredictionJob, targetId: string | null) => void,
  modelVersionId?: string,
) {
  const targetKey = domain === "network" ? "fragment_id" : "customer_id";
  return useMutation({
    mutationFn: async (targetId: string | null) => {
      const body =
        targetId === null ? { batch: true } : { [targetKey]: targetId };
      return (
        await apiClient.post<PredictionJob>(
          API_ENDPOINTS.predictionJobs.submit(domain),
          { ...body, model_version_id: modelVersionId },
        )
      ).data;
    },
    onSuccess,
  });
}
