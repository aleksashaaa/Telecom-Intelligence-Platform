import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Input, Select, Space, Typography } from "antd";

import { useModelsQuery } from "@/entities/model-registry";
import {
  JOB_STATUS_LABELS,
  isJobActive,
  isJobCompleted,
  usePredictionJobQuery,
  useStartPredictionJobMutation,
  type PredictionDomain,
} from "@/entities/prediction-job";
import { ApiError } from "@/shared/api";
import { UI_CONFIG } from "@/shared/config";
import { EllipsisText } from "@/shared/ui";

import styles from "./PredictionJobPanel.module.scss";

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

interface PredictionJobPanelProps {
  domain: PredictionDomain;
  modelId?: string;
  pinnedVersionId?: string;
}

export default function PredictionJobPanel({
  domain,
  modelId,
  pinnedVersionId,
}: PredictionJobPanelProps) {
  const copy = DOMAIN_COPY[domain];
  const storageKey = pinnedVersionId
    ? UI_CONFIG.storageKeys.predictionJobVersion(pinnedVersionId)
    : modelId
      ? UI_CONFIG.storageKeys.predictionJobModel(modelId)
      : UI_CONFIG.storageKeys.predictionJob(domain);
  const [jobId, setJobId] = useState(() => sessionStorage.getItem(storageKey));
  const [target, setTarget] = useState("");
  const [modelVersionId, setModelVersionId] = useState<string>();
  const registry = useModelsQuery();
  const model = registry.data?.find((entry) =>
    modelId ? entry.model_id === modelId : entry.domain === domain,
  );
  const versions = model?.versions ?? [];
  const champion = versions.find((version) => version.alias === "champion");
  const defaultVersionLabel = champion
    ? `Champion · ${champion.model_version_id}`
    : "No Champion configured";
  const runVersionId = pinnedVersionId ?? modelVersionId;
  const queryClient = useQueryClient();

  const start = useStartPredictionJobMutation(
    domain,
    (job) => {
      sessionStorage.setItem(storageKey, job.job_id);
      setJobId(job.job_id);
    },
    runVersionId,
  );
  const status = usePredictionJobQuery(jobId);

  const job = status.data;
  useEffect(() => {
    if (job && !isJobActive(job)) {
      void queryClient.invalidateQueries({ queryKey: ["prediction-runs", domain] });
      if (isJobCompleted(job)) {
        const keys = domain === "network"
          ? ["network-windows"]
          : ["customers", "customer", "customer-history"];
        for (const key of keys) {
          void queryClient.invalidateQueries({ queryKey: [key] });
        }
      }
    }
  }, [domain, job, queryClient]);
  const missing =
    status.error instanceof ApiError && status.error.status === 404;
  const busy =
    start.isPending || (Boolean(jobId) && !missing && isJobActive(job));
  const canRun = Boolean(
    model &&
      versions.length > 0 &&
      (pinnedVersionId
        ? versions.some((version) => version.model_version_id === pinnedVersionId)
        : champion || modelVersionId),
  );

  const clearTrackedJob = () => {
    sessionStorage.removeItem(storageKey);
    setJobId(null);
  };

  return (
    <Card
      title={
        pinnedVersionId
          ? "Predictions with this model version"
          : modelId
            ? "Predictions with this model"
            : copy.title
      }
    >
      <Space direction="vertical">
        {pinnedVersionId ? (
          <Typography.Text>
            Version: <strong>{pinnedVersionId}</strong>
          </Typography.Text>
        ) : modelId && (
          <Typography.Text type="secondary">
            Choose a version to run, or leave it empty to use the Champion.
          </Typography.Text>
        )}
        {!pinnedVersionId && (
          <Select
            aria-label="Model version"
            className={styles.modelSelect}
            value={modelVersionId}
            placeholder={defaultVersionLabel}
            allowClear
            disabled={busy}
            loading={registry.isLoading}
            onChange={setModelVersionId}
            optionRender={(option) => <EllipsisText>{option.label}</EllipsisText>}
            labelRender={(props) => <EllipsisText>{props.label}</EllipsisText>}
            options={versions.map((version) => ({
              value: version.model_version_id,
              label: version.alias === "champion"
                ? `${version.model_version_id} · Champion`
                : version.model_version_id,
            }))}
          />
        )}
        {registry.error && <Alert type="warning" title="Could not load model versions" />}
        {!registry.isLoading && !registry.error && versions.length === 0 && (
          <Alert
            type="warning"
            title="No model versions are available for predictions"
          />
        )}
        <Input
          aria-label={copy.targetLabel}
          placeholder={copy.targetLabel}
          value={target}
          onChange={(event) => setTarget(event.target.value)}
        />
        <Space wrap>
          <Button
            type="primary"
            disabled={busy || !canRun || !target.trim()}
            onClick={() => start.mutate(target.trim())}
          >
            {copy.singleAction}
          </Button>
          <Button
            disabled={busy || !canRun}
            onClick={() => start.mutate(null)}
          >
            {copy.batchAction}
          </Button>
        </Space>
        {jobId && !missing && (
          <Space size="small">
            <Typography.Text role="status">
              {job ? JOB_STATUS_LABELS[job.status] : "Loading job status"}
              {job?.model_version_id && ` · ${job.model_version_id}`}
              {job &&
                job.total !== null &&
                ` · ${job.processed ?? 0}/${job.total}`}
            </Typography.Text>
            <Button type="link" size="small" onClick={clearTrackedJob}>
              Clear
            </Button>
          </Space>
        )}
        {start.error && <Alert type="error" title={start.error.message} />}
        {status.error && <Alert type="warning" title={status.error.message} />}
        {job?.error && <Alert type="error" title={job.error} />}
      </Space>
    </Card>
  );
}
