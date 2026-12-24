import { useState } from "react";
import { Alert, Button, Card, Input, Space, Typography } from "antd";

import {
  JOB_STATUS_LABELS,
  isJobActive,
  usePredictionJobQuery,
  useStartPredictionJobMutation,
  type PredictionDomain,
} from "@/entities/prediction-job";
import { ApiError } from "@/shared/api";
import { UI_CONFIG } from "@/shared/config";

const DOMAIN_COPY: Record<
  PredictionDomain,
  {
    title: string;
    targetLabel: string;
    singleAction: string;
    batchAction: string;
  }
> = {
  customers: {
    title: "Customer churn predictions",
    targetLabel: "Customer ID",
    singleAction: "Run for this customer",
    batchAction: "Run for all customers",
  },
  network: {
    title: "Network anomaly predictions",
    targetLabel: "Fragment ID",
    singleAction: "Run for this fragment",
    batchAction: "Run for all fragments",
  },
};

export default function PredictionJobPanel({
  domain,
}: {
  domain: PredictionDomain;
}) {
  const copy = DOMAIN_COPY[domain];
  const storageKey = UI_CONFIG.storageKeys.predictionJob(domain);
  const [jobId, setJobId] = useState(() => sessionStorage.getItem(storageKey));
  const [target, setTarget] = useState("");

  const start = useStartPredictionJobMutation(domain, (job) => {
    sessionStorage.setItem(storageKey, job.job_id);
    setJobId(job.job_id);
  });
  const status = usePredictionJobQuery(jobId);

  const job = status.data;
  const missing =
    status.error instanceof ApiError && status.error.status === 404;
  const busy =
    start.isPending || (Boolean(jobId) && !missing && isJobActive(job));

  return (
    <Card title={copy.title}>
      <Space direction="vertical">
        <Input
          aria-label={copy.targetLabel}
          placeholder={copy.targetLabel}
          value={target}
          onChange={(event) => setTarget(event.target.value)}
        />
        <Space wrap>
          <Button
            type="primary"
            disabled={busy || !target.trim()}
            onClick={() => start.mutate(target.trim())}
          >
            {copy.singleAction}
          </Button>
          <Button disabled={busy} onClick={() => start.mutate(null)}>
            {copy.batchAction}
          </Button>
        </Space>
        {jobId && !missing && (
          <Typography.Text role="status">
            {job ? JOB_STATUS_LABELS[job.status] : "Loading job status"}
            {job &&
              job.total !== null &&
              ` · ${job.processed ?? 0}/${job.total}`}
          </Typography.Text>
        )}
        {start.error && <Alert type="error" title={start.error.message} />}
        {status.error && <Alert type="warning" title={status.error.message} />}
        {job?.error && <Alert type="error" title={job.error} />}
      </Space>
    </Card>
  );
}
