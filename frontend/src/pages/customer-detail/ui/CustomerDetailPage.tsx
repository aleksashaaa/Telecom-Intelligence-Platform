import { useState } from "react";
import { UserOutlined } from "@ant-design/icons";
import { Button, Col, Row, Space } from "antd";
import { Link, useParams } from "react-router-dom";

import {
  useCustomerHistoryQuery,
  useCustomerQuery,
} from "@/entities/customer/api/customerApi";
import {
  BillingCard,
  PredictionCard,
  PredictionHistoryTable,
  ProfileCard,
  ServicesTable,
} from "@/features/customer-details";
import { ROUTES } from "@/shared/config";
import { PageHeader, PageState } from "@/shared/ui";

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

      <PageHeader icon={<UserOutlined />} title={`Customer ${customerId}`} />

      <PageState
        loading={customer.isLoading}
        error={customer.error?.message}
        onRetry={() => void customer.refetch()}
      >
        {data && (
          <Space direction="vertical" size="middle" style={{ display: "flex" }}>
            <Row gutter={[16, 16]}>
              {/* Profile - Left Column */}
              <Col xs={24} lg={12} style={{ display: "flex" }}>
                <ProfileCard
                  profile={data.profile}
                  location={data.location}
                  status={data.status}
                  contract_type={data.contract_type}
                  payment_method={data.payment_method}
                />
              </Col>

              {/* Prediction and Billing - Right Column Stacked */}
              <Col xs={24} lg={12}>
                <Space
                  direction="vertical"
                  size="middle"
                  style={{ display: "flex", height: "100%" }}
                >
                  <PredictionCard prediction={data.prediction} />
                  <BillingCard billing={data.billing} />
                </Space>
              </Col>
            </Row>

            <ServicesTable services={data.services} />

            <PredictionHistoryTable
              data={history.data}
              page={page}
              isLoading={history.isLoading}
              error={history.error?.message}
              onPageChange={setPage}
              onRetry={() => void history.refetch()}
            />
          </Space>
        )}
      </PageState>
    </Space>
  );
}
