import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Descriptions,
  Empty,
  Row,
  Space,
  Spin,
  Typography,
} from "antd";

import { ModelVersionLink } from "@/entities/model-registry";
import {
  PredictionStatusTag,
  type FragmentSeriesCollection,
  type NetworkFragmentDetail as NetworkFragment,
} from "@/entities/network";
import {
  JOB_STATUS_LABELS,
  type PredictionJob,
} from "@/entities/prediction-job";
import { NETWORK_KPIS, type NetworkKpi } from "@/shared/config";
import { formatTimeRange } from "@/shared/lib";
import {
  ExpandButton,
  FullscreenModal,
  TimeSeriesChart,
  type TimeSeriesPoint,
} from "@/shared/ui";

import styles from "./NetworkWindowDetail.module.scss";

interface NetworkWindowDetailProps {
  detail: NetworkFragment;
  series: FragmentSeriesCollection | undefined;
  seriesLoading: boolean;
  seriesError: string | undefined;
  visibleKpis: NetworkKpi[];
  onVisibleKpisChange: (kpis: NetworkKpi[]) => void;
  job: PredictionJob | undefined;
  jobBusy: boolean;
  jobError: string | undefined;
  onRunAnalysis: () => void;
}

export function NetworkWindowDetail({
  detail,
  series,
  seriesLoading,
  seriesError,
  visibleKpis,
  onVisibleKpisChange,
  job,
  jobBusy,
  jobError,
  onRunAnalysis,
}: NetworkWindowDetailProps) {
  const { fragment, source_file: sourceFile, prediction } = detail;
  const [expandedKpi, setExpandedKpi] = useState<NetworkKpi | null>(null);

  const getPoints = (kpi: NetworkKpi): TimeSeriesPoint[] | null => {
    const values = series?.series[kpi];
    if (!series || !values) return null;
    return series.timestamps.map((timestamp, index) => ({
      timestamp,
      value: values[index] ?? null,
    }));
  };

  const expandedPoints = expandedKpi ? getPoints(expandedKpi) : null;

  return (
    <>
      <Space direction="vertical" size="large" className={styles.stack}>
        <Card title="Window details">
          <Descriptions size="small" column={{ xs: 1, sm: 2 }}>
            <Descriptions.Item label="Source file">
              {sourceFile.file_path}
            </Descriptions.Item>
            <Descriptions.Item label="Scenario">
              {sourceFile.scenario ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Chunk">
              {fragment.chunk_index}
            </Descriptions.Item>
            <Descriptions.Item label="Interval">
              {formatTimeRange(fragment.start_time, fragment.end_time)}
            </Descriptions.Item>
            <Descriptions.Item label="Samples">
              {fragment.num_timesteps} at {fragment.sampling_rate_hz} Hz
            </Descriptions.Item>
            <Descriptions.Item label="Application">
              {fragment.application ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Zone">
              {fragment.zone ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Mobility">
              {fragment.mobility ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Congestion">
              {fragment.congestion ?? "—"}
            </Descriptions.Item>
          </Descriptions>
        </Card>

        <Card title="Anomaly prediction">
          <Space direction="vertical" size="middle">
            {prediction ? (
              <Space direction="vertical">
                <PredictionStatusTag prediction={prediction} />
                <div>Model version: <ModelVersionLink versionId={prediction.model_version_id} /></div>
              </Space>
            ) : (
              <Button type="primary" disabled={jobBusy} onClick={onRunAnalysis}>
                Run analysis
              </Button>
            )}
            {job && (
              <Typography.Text role="status">
                {JOB_STATUS_LABELS[job.status]}
                {job.model_version_id ? ` · ${job.model_version_id}` : ""}
                {job.error ? ` · ${job.error}` : ""}
              </Typography.Text>
            )}
            {jobError && <Alert type="error" title={jobError} />}
          </Space>
        </Card>

        <Card title="KPI time series">
          <Space direction="vertical" size="middle" style={{ display: "flex" }}>
            <Typography.Text type="secondary">
              Each chart uses its own value scale. Toggle metrics to focus on
              the series you want to compare.
            </Typography.Text>
            <Space wrap>
              <Button
                size="small"
                onClick={() => onVisibleKpisChange([...NETWORK_KPIS])}
              >
                Show all
              </Button>
              <Button size="small" onClick={() => onVisibleKpisChange([])}>
                Hide all
              </Button>
              <Typography.Text type="secondary">
                {visibleKpis.length} of {NETWORK_KPIS.length} metrics shown
              </Typography.Text>
            </Space>
            <Checkbox.Group<NetworkKpi>
              options={NETWORK_KPIS.map((kpi) => ({ label: kpi, value: kpi }))}
              value={visibleKpis}
              onChange={onVisibleKpisChange}
            />
            {seriesError && <Alert type="error" title={seriesError} />}
            {seriesLoading ? (
              <Spin />
            ) : visibleKpis.length === 0 ? (
              <Empty description="Choose one or more metrics to display" />
            ) : (
              <Row gutter={[16, 16]}>
                {visibleKpis.map((kpi) => {
                  const points = getPoints(kpi);
                  if (!points) return null;
                  return (
                    <Col xs={24} xl={12} key={kpi}>
                      <Card
                        size="small"
                        title={kpi}
                        extra={
                          <ExpandButton
                            label={`Open ${kpi} chart fullscreen`}
                            onClick={() => setExpandedKpi(kpi)}
                          />
                        }
                      >
                        <TimeSeriesChart
                          points={points}
                          ariaLabel={`${kpi} time series`}
                        />
                      </Card>
                    </Col>
                  );
                })}
              </Row>
            )}
          </Space>
        </Card>
      </Space>
      <FullscreenModal
        open={expandedKpi !== null}
        title={expandedKpi ? `${expandedKpi} time series` : ""}
        onClose={() => setExpandedKpi(null)}
      >
        {expandedKpi && expandedPoints && (
          <TimeSeriesChart
            points={expandedPoints}
            height={560}
            ariaLabel={`${expandedKpi} time series fullscreen`}
          />
        )}
      </FullscreenModal>
    </>
  );
}
