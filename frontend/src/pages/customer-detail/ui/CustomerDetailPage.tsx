import { useState } from "react";
import { Button, Col, Row, Space, Typography } from "antd";
import { Link, useParams } from "react-router-dom";

import {
  useCustomerHistoryQuery,
  useCustomerQuery,
} from "@/entities/customer/api/customerApi";
import { ROUTES } from "@/shared/config";
import { PageState } from "@/shared/ui";

import { BillingCard } from "./BillingCard";
import { PredictionCard } from "./PredictionCard";
import { PredictionHistoryTable } from "./PredictionHistoryTable";
import { ProfileCard } from "./ProfileCard";
import { ServicesTable } from "./ServicesTable";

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
            {/* Profile, Prediction, and Billing in one Row */}
            <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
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

            {/* Services Table */}
            <ServicesTable services={data.services} />

            {/* Prediction History */}
            <PredictionHistoryTable
              data={history.data}
              page={page}
              isLoading={history.isLoading}
              error={history.error?.message}
              onPageChange={setPage}
              onRetry={() => void history.refetch()}
            />
          </>
        )}
      </PageState>
    </Space>
  );
}
