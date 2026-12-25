/**
 * Customer Billing Card Component
 */

import { Card, Descriptions, Typography } from "antd";

import type { CustomerDetail } from "@/entities/customer/api/customerApi";

type BillingCardProps = Pick<CustomerDetail, "billing">;

const display = (value: string | null | undefined) => value ?? "—";

export function BillingCard({ billing }: BillingCardProps) {
  return (
    <Card title="Billing">
      {billing ? (
        <Descriptions column={1} size="small">
          <Descriptions.Item label="Monthly charge">
            ${display(billing.monthly_charge)}
          </Descriptions.Item>
          <Descriptions.Item label="Total charges">
            ${display(billing.total_charges)}
          </Descriptions.Item>
          <Descriptions.Item label="Total revenue">
            ${display(billing.total_revenue)}
          </Descriptions.Item>
        </Descriptions>
      ) : (
        <Typography.Text type="secondary">
          No billing data available.
        </Typography.Text>
      )}
    </Card>
  );
}
