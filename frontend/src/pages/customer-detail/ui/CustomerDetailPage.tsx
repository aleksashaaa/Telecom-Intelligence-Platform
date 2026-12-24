import { useState } from "react";
import {
  Button,
  Card,
  Col,
  Descriptions,
  Row,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import { Link, useParams } from "react-router-dom";
import {
  useCustomerHistoryQuery,
  useCustomerQuery,
  type PredictionHistory,
} from "@/entities/customer/api/customerApi";
import { ROUTES } from "@/shared/config";
import { formatDateTime, formatPercent } from "@/shared/lib";
import { PageState } from "@/shared/ui";

const display = (value: string | null | undefined) => value ?? "—";

export default function CustomerDetailPage() {
  const { customerId } = useParams<{ customerId: string }>();
  const [page, setPage] = useState(1);
  const customer = useCustomerQuery(customerId);
  const history = useCustomerHistoryQuery(customerId, page);
  const data = customer.data;

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <Link to={ROUTES.customers}>
        <Button>Back to customers</Button>
      </Link>

      <Typography.Title level={3}>Customer {customerId}</Typography.Title>

      <PageState
        loading={customer.isLoading}
        error={customer.error?.message}
        onRetry={() => void customer.refetch()}
      >
        {data && (
          <>
            {/* Profile, Prediction, and Billing Row */}
            <Row gutter={[16, 16]}>
              <Col xs={24} lg={12}>
                <Card title="Profile">
                  <Descriptions column={1} size="small">
                    <Descriptions.Item label="Status">
                      {data.status?.status ?? "—"}
                    </Descriptions.Item>
                    <Descriptions.Item label="Location">
                      {`${data.location.city}, ${data.location.state}, ${data.location.country} ${data.location.zip_code}`}
                    </Descriptions.Item>
                    <Descriptions.Item label="Gender">
                      {data.profile.gender}
                    </Descriptions.Item>
                    <Descriptions.Item label="Tenure">
                      {data.profile.tenure_months} months
                    </Descriptions.Item>
                    <Descriptions.Item label="Contract">
                      {data.contract_type}
                    </Descriptions.Item>
                    <Descriptions.Item label="Internet">
                      {data.profile.internet_service_type}
                    </Descriptions.Item>
                    <Descriptions.Item label="Payment method">
                      {data.payment_method}
                    </Descriptions.Item>
                    <Descriptions.Item label="CLTV">
                      {display(data.status?.cltv)}
                    </Descriptions.Item>
                  </Descriptions>
                </Card>
              </Col>

              <Col xs={24} lg={12}>
                <Space
                  direction="vertical"
                  size="middle"
                  style={{ display: "flex" }}
                >
                  <Card title="Current churn prediction">
                    {data.prediction ? (
                      <Descriptions column={1} size="small">
                        <Descriptions.Item label="Risk">
                          <Tag
                            color={
                              data.prediction.risk_level === "High"
                                ? "red"
                                : data.prediction.risk_level === "Medium"
                                  ? "orange"
                                  : "green"
                            }
                          >
                            {data.prediction.risk_level}
                          </Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="Churn probability">
                          {formatPercent(
                            Number(data.prediction.churn_probability),
                          )}
                        </Descriptions.Item>
                        <Descriptions.Item label="Model version">
                          {data.prediction.model_version_id}
                        </Descriptions.Item>
                        <Descriptions.Item label="Predicted at">
                          {formatDateTime(data.prediction.predicted_at)}
                        </Descriptions.Item>
                      </Descriptions>
                    ) : (
                      <Typography.Text type="secondary">
                        No prediction available.
                      </Typography.Text>
                    )}
                  </Card>

                  <Card title="Billing">
                    {data.billing ? (
                      <Descriptions column={1} size="small">
                        <Descriptions.Item label="Monthly charge">
                          {display(data.billing.monthly_charge)}
                        </Descriptions.Item>
                        <Descriptions.Item label="Total charges">
                          {display(data.billing.total_charges)}
                        </Descriptions.Item>
                        <Descriptions.Item label="Total revenue">
                          {display(data.billing.total_revenue)}
                        </Descriptions.Item>
                      </Descriptions>
                    ) : (
                      <Typography.Text type="secondary">
                        No billing data available.
                      </Typography.Text>
                    )}
                  </Card>
                </Space>
              </Col>
            </Row>

            {/* Services Table */}
            <Card title="Services" style={{ marginTop: 16 }}>
              <Table
                rowKey={(row) => row.service.service_instance_id}
                dataSource={data.services}
                pagination={false}
                columns={[
                  { title: "Product", render: (_, row) => row.product.name },
                  {
                    title: "Category",
                    render: (_, row) => row.product.category,
                  },
                  {
                    title: "Monthly price",
                    render: (_, row) => display(row.service.monthly_price),
                  },
                  {
                    title: "Status",
                    render: (_, row) =>
                      row.service.ended_at ? (
                        <Tag>Ended</Tag>
                      ) : (
                        <Tag color="green">Active</Tag>
                      ),
                  },
                ]}
              />
            </Card>

            {/* Prediction History */}
            <Card title="Prediction history" style={{ marginTop: 16 }}>
              <PageState
                loading={history.isLoading}
                error={history.error?.message}
                onRetry={() => void history.refetch()}
              >
                <Table<PredictionHistory>
                  rowKey="prediction_id"
                  dataSource={history.data?.items ?? []}
                  scroll={{ x: 600 }}
                  pagination={{
                    current: page,
                    pageSize: 10,
                    total: history.data?.total ?? 0,
                    showSizeChanger: false,
                    onChange: setPage,
                  }}
                  columns={[
                    {
                      title: "Date",
                      dataIndex: "predicted_at",
                      render: (value: string) => formatDateTime(value),
                    },
                    { title: "Risk", dataIndex: "risk_level" },
                    {
                      title: "Churn probability",
                      dataIndex: "churn_probability",
                      render: (value: string) => formatPercent(Number(value)),
                    },
                    { title: "Model version", dataIndex: "model_version_id" },
                    { title: "Trigger", dataIndex: "trigger_reason" },
                  ]}
                />
              </PageState>
            </Card>
          </>
        )}
      </PageState>
    </Space>
  );
}
