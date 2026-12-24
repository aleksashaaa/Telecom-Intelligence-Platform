export interface LastPredictionRun {
  run_id: string;
  model_version_id: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  total_customers: number;
  processed: number;
  skipped: number;
  failed: number;
}

export interface LastEtlBatch {
  batch_id: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  mode: string;
  notes: string | null;
}

export interface DashboardSummary {
  total_customers: number;
  high_risk_customers: number;
  high_risk_share: number;
  last_prediction_run: LastPredictionRun | null;
  last_etl_batch: LastEtlBatch | null;
}
