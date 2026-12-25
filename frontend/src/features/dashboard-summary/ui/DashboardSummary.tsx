import { ApiOutlined, HistoryOutlined, TeamOutlined } from "@ant-design/icons";
import { Card, Col, Row, Statistic, Table, Typography } from "antd";
import { Link } from "react-router-dom";

import { useDashboardSummaryQuery } from "@/entities/dashboard";
import { useNetworkSummaryQuery } from "@/entities/network";
import { ROUTES } from "@/shared/config";
import { formatDateTime, formatPercent } from "@/shared/lib";
import { PageState } from "@/shared/ui";

import styles from "./DashboardSummary.module.scss";
import { RiskChart } from "./RiskChart";

export function DashboardSummary() {
  const summary = useDashboardSummaryQuery();
  const network = useNetworkSummaryQuery();
  const data = summary.data;
  const lastRun = data?.last_prediction_run;
  const lastBatch = data?.last_etl_batch;
  const lastNetworkRun = data?.last_network_run;

  return (
    <div className={styles.dashboard}>
      <section className={styles.section} aria-labelledby="customers-heading">
        <Typography.Title
          id="customers-heading"
          level={4}
          className={styles.heading}
        >
          <TeamOutlined className={styles.headingIcon} aria-hidden="true" />{" "}
          Customers
        </Typography.Title>
        <PageState
          loading={summary.isPending}
          error={summary.error?.message}
          onRetry={() => void summary.refetch()}
        >
          {data && (
            <>
              <Row gutter={[16, 16]}>
                <Col xs={24} sm={12}>
                  <Card className={styles.card}>
                    <Statistic title="Customers" value={data.total_customers} />
                  </Card>
                </Col>
                <Col xs={24} sm={12}>
                  <Card className={styles.card}>
                    <Typography.Text strong>
                      Customer risk distribution
                    </Typography.Text>
                    <RiskChart counts={data.risk_counts} />
                    <Typography.Text type="secondary">
                      {data.without_prediction} without prediction
                    </Typography.Text>
                  </Card>
                </Col>
              </Row>
              <Card title="Highest customer churn risk">
                <Table
                  rowKey="customer_id"
                  dataSource={data.high_risk_predictions}
                  pagination={false}
                  scroll={{ x: 500 }}
                  locale={{ emptyText: "No high-risk predictions" }}
                  columns={[
                    {
                      title: "Customer",
                      dataIndex: "customer_id",
                      render: (id: string) => (
                        <Link
                          to={ROUTES.customerDetail(encodeURIComponent(id))}
                        >
                          {id}
                        </Link>
                      ),
                    },
                    {
                      title: "Churn probability",
                      dataIndex: "churn_probability",
                      render: (value: string) => formatPercent(Number(value)),
                    },
                    {
                      title: "Predicted",
                      dataIndex: "predicted_at",
                      render: formatDateTime,
                    },
                  ]}
                />
              </Card>
            </>
          )}
        </PageState>
      </section>

      <section className={styles.section} aria-labelledby="network-heading">
        <Typography.Title
          id="network-heading"
          level={4}
          className={styles.heading}
        >
          <ApiOutlined className={styles.headingIcon} aria-hidden="true" />{" "}
          Network
        </Typography.Title>
        <PageState
          loading={network.isPending}
          error={network.error?.message}
          onRetry={() => void network.refetch()}
        >
          {network.data && (
            <Row gutter={[16, 16]}>
              <Col xs={24} sm={12} lg={6}>
                <Card className={styles.card}>
                  <Statistic title="Windows" value={network.data.fragments} />
                </Card>
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <Card className={styles.card}>
                  <Statistic
                    title="Analyzed"
                    value={network.data.predicted_fragments}
                  />
                </Card>
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <Card className={styles.card}>
                  <Statistic title="Anomalies" value={network.data.anomalies} />
                </Card>
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <Card className={styles.card}>
                  <Statistic
                    title="Without prediction"
                    value={
                      network.data.fragments - network.data.predicted_fragments
                    }
                  />
                </Card>
              </Col>
            </Row>
          )}
        </PageState>
        <PageState
          loading={summary.isPending}
          error={summary.error?.message}
          onRetry={() => void summary.refetch()}
        >
          {data && (
            <Card title="Recent anomalous windows">
              <Table
                rowKey="fragment_id"
                dataSource={data.recent_anomalies}
                pagination={false}
                scroll={{ x: 500 }}
                locale={{ emptyText: "No anomalous predictions" }}
                columns={[
                  {
                    title: "Window",
                    dataIndex: "fragment_id",
                    render: (id: string) => (
                      <Link to={ROUTES.networkWindowDetail(id)}>{id}</Link>
                    ),
                  },
                  { title: "Score", dataIndex: "anomaly_score" },
                  {
                    title: "Predicted",
                    dataIndex: "predicted_at",
                    render: formatDateTime,
                  },
                ]}
              />
            </Card>
          )}
        </PageState>
      </section>

      <section className={styles.section} aria-labelledby="activity-heading">
        <Typography.Title
          id="activity-heading"
          level={4}
          className={styles.heading}
        >
          <HistoryOutlined className={styles.headingIcon} aria-hidden="true" />{" "}
          Activity
        </Typography.Title>
        <PageState
          loading={summary.isPending}
          error={summary.error?.message}
          onRetry={() => void summary.refetch()}
        >
          {data && (
            <Row gutter={[16, 16]}>
              <Col xs={24} md={8}>
                <Card className={styles.card}>
                  <Statistic
                    title="Last customer prediction run"
                    value={lastRun?.status ?? "—"}
                  />
                  <Typography.Text type="secondary">
                    {lastRun
                      ? `${formatDateTime(lastRun.started_at)} · ${lastRun.processed}/${lastRun.total_customers} processed`
                      : "No customer prediction runs yet"}
                  </Typography.Text>
                </Card>
              </Col>
              <Col xs={24} md={8}>
                <Card className={styles.card}>
                  <Statistic
                    title="Last network prediction run"
                    value={lastNetworkRun?.status ?? "—"}
                  />
                  <Typography.Text type="secondary">
                    {lastNetworkRun
                      ? `${formatDateTime(lastNetworkRun.started_at)} · ${lastNetworkRun.processed}/${lastNetworkRun.total_fragments} processed`
                      : "No network prediction runs yet"}
                  </Typography.Text>
                  <div>
                    <Link to={ROUTES.models}>View prediction runs</Link>
                  </div>
                </Card>
              </Col>
              <Col xs={24} md={8}>
                <Card className={styles.card}>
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
      </section>
    </div>
  );
}
