/**
 * Customer Billing Card Component
 */

import { Card, Descriptions, Typography } from "antd";

interface BillingCardProps {
  billing?: {
    monthly_charge: string;
    total_charges: string | null;
    total_revenue: string;
  };
}

const display = (value: string | null | undefined) => value ?? "—";

export function BillingCard({ billing }: BillingCardProps) {
  return (
    <Card title="Billing" style={{ width: "100%", height: "100%" }}>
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
