/**
 * Customer Prediction History Table Component
 */

import { Card, Table } from "antd";

import { type PredictionHistory } from "@/entities/customer/api/customerApi";
import { formatDateTime, formatPercent } from "@/shared/lib";
import { PageState } from "@/shared/ui";

interface PredictionHistoryTableProps {
  data?: {
    items: PredictionHistory[];
    total: number;
  };
  page: number;
  isLoading: boolean;
  error?: string;
  onPageChange: (page: number) => void;
  onRetry: () => void;
}

export function PredictionHistoryTable({
  data,
  page,
  isLoading,
  error,
  onPageChange,
  onRetry,
}: PredictionHistoryTableProps) {
  return (
    <Card title="Prediction history">
      <PageState loading={isLoading} error={error} onRetry={onRetry}>
        <Table<PredictionHistory>
          rowKey="prediction_id"
          dataSource={data?.items ?? []}
          scroll={{ x: 600 }}
          pagination={{
            current: page,
            pageSize: 10,
            total: data?.total ?? 0,
            showSizeChanger: false,
            onChange: onPageChange,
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
  );
}
