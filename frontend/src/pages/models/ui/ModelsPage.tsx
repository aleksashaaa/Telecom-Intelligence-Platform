import { ExperimentOutlined } from "@ant-design/icons";
import { Card, Col, Row, Space, Tag, Typography } from "antd";
import { Link } from "react-router-dom";

import { useModelsQuery } from "@/entities/model-registry";
import PredictionJobPanel from "@/features/prediction-job-panel";
import { PredictionRuns } from "@/features/prediction-runs";
import { ROUTES } from "@/shared/config";
import { PageHeader, PageState } from "@/shared/ui";

export default function ModelsPage() {
  const models = useModelsQuery();

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <PageHeader icon={<ExperimentOutlined />} title="Models & Runs" />
      <PageState
        loading={models.isLoading}
        error={models.error?.message}
        empty={models.data?.length === 0}
        emptyText="No registered models"
        onRetry={() => void models.refetch()}
      >
        <Row gutter={[16, 16]}>
          {models.data?.map((model) => {
            const champion = model.versions.find((version) => version.alias === "champion");
            return (
              <Col xs={24} lg={12} key={model.model_id}>
                <Card title={<Link to={ROUTES.modelDetail(model.model_id)}>{model.name}</Link>}>
                  <Space direction="vertical">
                    <Typography.Text>{model.versions.length} versions</Typography.Text>
                    {champion ? (
                      <Typography.Text>
                        <Tag color="green">Champion</Tag>{champion.model_version_id}
                      </Typography.Text>
                    ) : <Typography.Text type="secondary">No champion selected</Typography.Text>}
                    <Link to={ROUTES.modelDetail(model.model_id)}>View versions and metrics</Link>
                  </Space>
                </Card>
              </Col>
            );
          })}
        </Row>
      </PageState>
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}><PredictionJobPanel domain="customers" /></Col>
        <Col xs={24} lg={12}><PredictionJobPanel domain="network" /></Col>
      </Row>
      <PredictionRuns />
    </Space>
  );
}
