import { Card, Col, Row, Statistic, Typography } from "antd";

import { useDashboardSummaryQuery } from "@/entities/dashboard";
import PredictionJobPanel from "@/features/prediction-job-panel";
import { formatDateTime, formatPercent } from "@/shared/lib";
import { PageState } from "@/shared/ui";

import styles from "./DashboardPage.module.scss";

const { Title, Paragraph } = Typography;

export default function DashboardPage() {
  const summary = useDashboardSummaryQuery();
  const data = summary.data;
  const lastRun = data?.last_prediction_run;
  const lastBatch = data?.last_etl_batch;

  return (
    <>
      <Title level={3}>Dashboard</Title>
      <Paragraph type="secondary">
        Customer counts and the latest prediction and ETL activity.
      </Paragraph>
      <PageState
        loading={summary.isPending}
        error={summary.error?.message}
        onRetry={() => void summary.refetch()}
      >
        {data && (
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic title="Customers" value={data.total_customers} />
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="High risk"
                  value={data.high_risk_customers}
                  suffix={
                    data.total_customers > 0
                      ? `(${formatPercent(data.high_risk_share)})`
                      : undefined
                  }
                />
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Last prediction run"
                  value={lastRun?.status ?? "—"}
                />
                <Typography.Text type="secondary">
                  {lastRun
                    ? `${formatDateTime(lastRun.started_at)} · ${lastRun.processed}/${lastRun.total_customers}`
                    : "No prediction runs yet"}
                </Typography.Text>
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Last ETL batch"
                  value={lastBatch?.status ?? "—"}
                />
                <Typography.Text type="secondary">
                  {lastBatch
                    ? `${lastBatch.batch_id} · ${formatDateTime(lastBatch.started_at)}`
                    : "No ETL batches yet"}
                </Typography.Text>
              </Card>
            </Col>
          </Row>
        )}
      </PageState>
      <Row gutter={[16, 16]} className={styles.jobsRow}>
        <Col xs={24} lg={12}>
          <PredictionJobPanel domain="customers" />
        </Col>
        <Col xs={24} lg={12}>
          <PredictionJobPanel domain="network" />
        </Col>
      </Row>
    </>
  );
}
