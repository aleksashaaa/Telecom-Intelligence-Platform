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
  risk_counts: Record<"Low" | "Medium" | "High", number>;
  without_prediction: number;
  high_risk_share: number;
  last_prediction_run: LastPredictionRun | null;
  last_etl_batch: LastEtlBatch | null;
  high_risk_predictions: {
    customer_id: string;
    churn_probability: string;
    predicted_at: string;
  }[];
  recent_anomalies: {
    fragment_id: string;
    start_time: string;
    anomaly_score: string;
    predicted_at: string;
  }[];
  last_network_run: {
    started_at: string;
    status: string;
    total_fragments: number;
    processed: number;
  } | null;
}
