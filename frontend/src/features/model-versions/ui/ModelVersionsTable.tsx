import { Button, Descriptions, Table, Tag, type TableColumnsType } from "antd";
import { Link } from "react-router-dom";

import type { ModelVersion } from "@/entities/model-registry";
import { ROUTES } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";

const metrics = [
  ["roc_auc", "ROC AUC"],
  ["average_precision", "Average precision"],
  ["precision", "Precision"],
  ["recall", "Recall"],
  ["f1", "F1"],
] as const;

interface ModelVersionsTableProps {
  modelId: string;
  versions: ModelVersion[];
  championVersionId: string | null;
  onPromote?: (versionId: string) => void;
  pendingVersion?: string;
}

export function ModelVersionsTable({
  modelId, versions, championVersionId, onPromote, pendingVersion,
}: ModelVersionsTableProps) {
  const columns: TableColumnsType<ModelVersion> = [
    {
      title: "Version",
      dataIndex: "model_version_id",
      render: (versionId: string) => (
        <Link to={ROUTES.modelVersionDetail(modelId, versionId)}>
          {versionId}
        </Link>
      ),
    },
    {
      title: "Alias",
      render: (_, version) =>
        version.alias ? (
          <Tag color={version.alias === "champion" ? "green" : "blue"}>
            {version.alias === "champion" ? "Champion" : version.alias}
          </Tag>
        ) : "—",
    },
    { title: "Algorithm", render: (_, version) => version.algorithm ?? "—" },
    ...metrics.map(([key, title]) => ({
      title,
      key,
      align: "right" as const,
      sorter: (
        a: ModelVersion,
        b: ModelVersion,
        order?: "ascend" | "descend" | null,
      ) => {
        const left = a.validation_metrics[key];
        const right = b.validation_metrics[key];
        if (left === undefined || right === undefined) {
          if (left === right) return 0;
          const missingLast = left === undefined ? 1 : -1;
          return order === "descend" ? -missingLast : missingLast;
        }
        return left - right;
      },
      render: (_: unknown, version: ModelVersion) =>
        version.validation_metrics[key]?.toFixed(4) ?? "—",
    })),
    {
      title: "Created",
      dataIndex: "created_when",
      render: (value: string) => formatDateTime(value),
    },
  ];
  const visibleColumns = onPromote
    ? [...columns, {
        title: "Production model",
        key: "default",
        render: (_: unknown, version: ModelVersion) =>
          version.model_version_id === championVersionId ? (
            <Tag color="green">Champion</Tag>
          ) : (
            <Button
              disabled={Boolean(pendingVersion)}
              loading={pendingVersion === version.model_version_id}
              onClick={() => onPromote(version.model_version_id)}
            >
              Promote to Champion
            </Button>
          ),
      }]
    : columns;
  return (
    <Table<ModelVersion>
      rowKey="model_version_id"
      columns={visibleColumns}
      dataSource={versions}
      scroll={{ x: 1000 }}
      locale={{ emptyText: "No versions registered" }}
      expandable={{
        expandedRowRender: (version) => (
          <Descriptions size="small" column={{ xs: 1, md: 2 }}>
            <Descriptions.Item label="MLflow version">{version.mlflow_version ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="MLflow run">{version.mlflow_run_id ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Feature version">{version.feature_version}</Descriptions.Item>
            <Descriptions.Item label="Preprocessing">{version.preprocessing_version ?? "—"}</Descriptions.Item>
            {Object.entries(version.validation_metrics).map(([key, value]) => (
              <Descriptions.Item key={key} label={key}>{value.toFixed(4)}</Descriptions.Item>
            ))}
          </Descriptions>
        ),
      }}
    />
  );
}
