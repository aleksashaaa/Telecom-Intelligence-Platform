import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/api";
import { API_ENDPOINTS, UI_CONFIG } from "@/shared/config";

export interface ImportBatch {
  batch_id: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  mode: string;
  source_files: Record<string, unknown>;
  row_counts: Record<string, unknown>;
  notes: string | null;
  issue_count: number;
}

export interface EtlIssue {
  issue_id: number;
  batch_id: string;
  issue_type: string;
  customer_id: string | null;
  field_name: string | null;
  source_value: string | null;
  other_value: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

interface Page<T> {
  items: T[];
  total: number;
}

function pageParams(page: number) {
  return {
    limit: UI_CONFIG.defaultPageSize,
    offset: (page - 1) * UI_CONFIG.defaultPageSize,
  };
}

export function useImportBatchesQuery(page: number) {
  return useQuery({
    queryKey: ["etl-batches", page],
    queryFn: async () =>
      (await apiClient.get<Page<ImportBatch>>(API_ENDPOINTS.etl.batches, {
        params: pageParams(page),
      })).data,
  });
}

export function useEtlIssuesQuery(page: number, batchId: string, issueType: string) {
  return useQuery({
    queryKey: ["etl-issues", page, batchId, issueType],
    queryFn: async () =>
      (await apiClient.get<Page<EtlIssue>>(API_ENDPOINTS.etl.issues, {
        params: {
          ...pageParams(page),
          batch_id: batchId || undefined,
          issue_type: issueType || undefined,
        },
      })).data,
  });
}
