/**
 * Customer Churn Prediction Card Component
 */

import { Card, Descriptions, Tag, Typography } from "antd";

import type { CustomerDetail } from "@/entities/customer/api/customerApi";
import { formatDateTime, formatPercent } from "@/shared/lib";

import { ModelVersionLink } from "@/entities/model-registry";

type PredictionCardProps = Pick<CustomerDetail, "prediction">;

export function PredictionCard({ prediction }: PredictionCardProps) {
  const getRiskColor = (risk: string) => {
    switch (risk) {
      case "High":
        return "red";
      case "Medium":
        return "orange";
      case "Low":
        return "green";
      default:
        return "default";
    }
  };

  return (
    <Card title="Current churn prediction">
      {prediction ? (
        <Descriptions column={1} size="small">
          <Descriptions.Item label="Risk">
            <Tag color={getRiskColor(prediction.risk_level)}>
              {prediction.risk_level}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="Churn probability">
            {formatPercent(Number(prediction.churn_probability))}
          </Descriptions.Item>
          <Descriptions.Item label="Model version">
            <ModelVersionLink versionId={prediction.model_version_id} />
          </Descriptions.Item>
          <Descriptions.Item label="Predicted at">
            {formatDateTime(prediction.predicted_at)}
          </Descriptions.Item>
        </Descriptions>
      ) : (
        <Typography.Text type="secondary">
          No prediction available.
        </Typography.Text>
      )}
    </Card>
  );
}
