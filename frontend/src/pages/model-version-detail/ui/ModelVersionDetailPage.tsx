import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Row,
  Space,
  Statistic,
  Tag,
  Typography,
} from "antd";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "@/shared/api";
import {
  useModelQuery,
  usePromoteChampionMutation,
} from "@/entities/model-registry";
import PredictionJobPanel from "@/features/prediction-job-panel";
import { ROUTES } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";
import { PageState } from "@/shared/ui";

export default function ModelVersionDetailPage() {
  const { modelId = "", versionId = "" } = useParams<{
    modelId: string;
    versionId: string;
  }>();
  const details = useModelQuery(modelId);
  const promoteChampion = usePromoteChampionMutation(modelId);
  const [promotionError, setPromotionError] = useState<string>();
  const model = details.data;
  const version = model?.versions.find(
    (candidate) => candidate.model_version_id === versionId,
  );
  const missingModel =
    details.error instanceof ApiError && details.error.status === 404;
  const isChampion = version?.alias === "champion";

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <Link to={ROUTES.modelDetail(modelId)}>Back to model versions</Link>
      <PageState
        loading={details.isLoading}
        error={missingModel ? undefined : details.error?.message}
        empty={missingModel || (!details.isLoading && !version)}
        emptyText={missingModel ? "Model not found" : "Model version not found"}
        onRetry={() => void details.refetch()}
      >
        {model && version && (
          <Space direction="vertical" size="large" style={{ display: "flex" }}>
            <div>
              <Typography.Title level={3} style={{ marginBottom: 4 }}>
                {version.model_version_id}
              </Typography.Title>
              <Typography.Text type="secondary">
                {model.name} · {version.algorithm ?? model.model_type}
              </Typography.Text>
            </div>

            <Card
              title="Version details"
              extra={
                isChampion ? (
                  <Tag color="green">Champion</Tag>
                ) : model.domain ? (
                  <Button
                    loading={promoteChampion.isPending}
                    disabled={promoteChampion.isPending}
                    onClick={() => {
                      setPromotionError(undefined);
                      promoteChampion.mutate(version.model_version_id, {
                        onError: (error) => setPromotionError(error.message),
                      });
                    }}
                  >
                    Promote to Champion
                  </Button>
                ) : null
              }
            >
              <Descriptions size="small" column={{ xs: 1, md: 2 }}>
                <Descriptions.Item label="Model">
                  {model.name}
                </Descriptions.Item>
                <Descriptions.Item label="Model type">
                  {model.model_type}
                </Descriptions.Item>
                <Descriptions.Item label="Created">
                  {formatDateTime(version.created_when)}
                </Descriptions.Item>
                <Descriptions.Item label="MLflow version">
                  {version.mlflow_version ?? "—"}
                </Descriptions.Item>
                <Descriptions.Item label="MLflow run">
                  {version.mlflow_run_id ?? "—"}
                </Descriptions.Item>
                <Descriptions.Item label="Feature version">
                  {version.feature_version}
                </Descriptions.Item>
                <Descriptions.Item label="Preprocessing">
                  {version.preprocessing_version ?? "—"}
                </Descriptions.Item>
              </Descriptions>
            </Card>

            {promotionError && <Alert type="error" title={promotionError} />}

            <Card title="Validation metrics">
              {Object.keys(version.validation_metrics).length > 0 ? (
                <Row gutter={[16, 16]}>
                  {Object.entries(version.validation_metrics)
                    .sort(([left], [right]) => left.localeCompare(right))
                    .map(([name, value]) => (
                      <Col xs={12} sm={8} md={6} xl={4} key={name}>
                        <Card size="small">
                          <Statistic
                            title={name.replaceAll("_", " ")}
                            value={value}
                            precision={4}
                          />
                        </Card>
                      </Col>
                    ))}
                </Row>
              ) : (
                <Typography.Text type="secondary">
                  No validation metrics are available for this version.
                </Typography.Text>
              )}
            </Card>

            {model.domain && (
              <PredictionJobPanel
                key={version.model_version_id}
                domain={model.domain}
                modelId={model.model_id}
                pinnedVersionId={version.model_version_id}
              />
            )}
          </Space>
        )}
      </PageState>
    </Space>
  );
}
