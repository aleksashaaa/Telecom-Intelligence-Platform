import { Alert, Button, Card, Space, Spin, Typography } from "antd";

import {
  PredictionStatusTag,
  type FragmentWindowItem,
} from "@/entities/network";
import {
  JOB_STATUS_LABELS,
  type PredictionJob,
} from "@/entities/prediction-job";
import { formatTime, formatTimeRange } from "@/shared/lib";
import { TimeSeriesChart, type TimeSeriesPoint } from "@/shared/ui";

import styles from "./NetworkWindowDetail.module.scss";

interface NetworkWindowDetailProps {
  windowItem: FragmentWindowItem;
  kpi: string;
  busy: boolean;
  job: PredictionJob | undefined;
  points: TimeSeriesPoint[] | undefined;
  seriesLoading: boolean;
  errors: Array<string | undefined>;
  onRunAnalysis: () => void;
}

export function NetworkWindowDetail({
  windowItem,
  kpi,
  busy,
  job,
  points,
  seriesLoading,
  errors,
  onRunAnalysis,
}: NetworkWindowDetailProps) {
  const { fragment, prediction } = windowItem;

  return (
    <Card title={`Window · ${kpi}`}>
      <Space direction="vertical" className={styles.stack}>
        <Typography.Text>
          {formatTimeRange(fragment.start_time, fragment.end_time)}
        </Typography.Text>
        {prediction ? (
          <Space wrap>
            <PredictionStatusTag prediction={prediction} />
            <Typography.Text>
              Score: {prediction.anomaly_score} · Threshold:{" "}
              {prediction.threshold}
            </Typography.Text>
          </Space>
        ) : (
          <Button type="primary" disabled={busy} onClick={onRunAnalysis}>
            Run analysis
          </Button>
        )}
        {job && (
          <Typography.Text role="status">
            Job: {JOB_STATUS_LABELS[job.status]}
            {job.error ? ` · ${job.error}` : ""}
          </Typography.Text>
        )}
        {errors
          .filter((message): message is string => Boolean(message))
          .map((message, index) => (
            <Alert key={`${index}-${message}`} type="error" title={message} />
          ))}
        {seriesLoading ? (
          <Spin />
        ) : (
          points &&
          points.length > 0 && (
            <>
              <TimeSeriesChart points={points} ariaLabel="KPI time series" />
              <Typography.Text type="secondary">
                {formatTime(points[0].timestamp)} —{" "}
                {formatTime(points[points.length - 1].timestamp)}
              </Typography.Text>
            </>
          )
        )}
      </Space>
    </Card>
  );
}
