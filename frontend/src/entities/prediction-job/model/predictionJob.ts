export type PredictionDomain = "customers" | "network";
export type JobStatus = "queued" | "running" | "success" | "partial" | "failed";

export interface PredictionJob {
  job_id: string;
  model_version_id?: string | null;
  status: JobStatus;
  run_id?: string | null;
  processed: number | null;
  total: number | null;
  error: string | null;
}

export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  queued: "Queued",
  running: "In progress",
  success: "Completed",
  partial: "Completed with errors",
  failed: "Failed",
};

export function isJobActive(job?: PredictionJob): boolean {
  return !job || job.status === "queued" || job.status === "running";
}

export function isJobCompleted(job?: PredictionJob): boolean {
  return Boolean(job && (job.status === "success" || job.status === "partial"));
}
