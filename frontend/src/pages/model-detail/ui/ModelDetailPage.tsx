import { useState } from "react";
import { Alert, Card, Descriptions, Space, Typography } from "antd";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "@/shared/api";
import {
  useModelQuery,
  usePromoteChampionMutation,
} from "@/entities/model-registry";
import { ModelVersionsTable } from "@/features/model-versions";
import { ROUTES } from "@/shared/config";
import { ExpandButton, FullscreenModal, PageState } from "@/shared/ui";

export default function ModelDetailPage() {
  const { modelId = "" } = useParams<{ modelId: string }>();
  const details = useModelQuery(modelId);
  const promoteChampion = usePromoteChampionMutation(modelId);
  const model = details.data;
  const champion = model?.versions.find(
    (version) => version.alias === "champion",
  );
  const missing =
    details.error instanceof ApiError && details.error.status === 404;
  const [tableExpanded, setTableExpanded] = useState(false);

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <Link to={ROUTES.models}>Back to models &amp; runs</Link>
      <Typography.Title level={3}>
        {model?.name ?? "Model details"}
      </Typography.Title>
      <PageState
        loading={details.isLoading}
        error={missing ? undefined : details.error?.message}
        empty={missing}
        emptyText="Model not found"
        onRetry={() => void details.refetch()}
      >
        {model && (
          <Space direction="vertical" size="middle" style={{ display: "flex" }}>
            <Card>
              <Descriptions size="small" column={1}>
                <Descriptions.Item label="Model type">
                  {model.model_type}
                </Descriptions.Item>
                <Descriptions.Item label="Champion">
                  {champion?.model_version_id ?? "No champion selected"}
                </Descriptions.Item>
              </Descriptions>
            </Card>
            {promoteChampion.error && (
              <Alert type="error" title={promoteChampion.error.message} />
            )}
            <Card
              title="Versions and validation metrics"
              extra={
                <ExpandButton
                  label="Open versions table fullscreen"
                  onClick={() => setTableExpanded(true)}
                />
              }
            >
              <ModelVersionsTable
                modelId={model.model_id}
                versions={model.versions}
                championVersionId={champion?.model_version_id ?? null}
                onPromote={
                  model.domain
                    ? (versionId) => promoteChampion.mutate(versionId)
                    : undefined
                }
                pendingVersion={
                  promoteChampion.isPending ? promoteChampion.variables : undefined
                }
              />
            </Card>
          </Space>
        )}
      </PageState>
      <FullscreenModal
        open={tableExpanded}
        title="Versions and validation metrics"
        onClose={() => setTableExpanded(false)}
      >
        {model && (
          <ModelVersionsTable
            modelId={model.model_id}
            versions={model.versions}
            championVersionId={champion?.model_version_id ?? null}
            onPromote={
              model.domain
                ? (versionId) => promoteChampion.mutate(versionId)
                : undefined
            }
            pendingVersion={
              promoteChampion.isPending ? promoteChampion.variables : undefined
            }
          />
        )}
      </FullscreenModal>
    </Space>
  );
}
