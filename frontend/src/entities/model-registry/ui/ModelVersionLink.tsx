import { Space, Tag, Typography } from "antd";
import { Link } from "react-router-dom";

import { useModelsQuery } from "../api/modelRegistryApi";
import { ROUTES } from "@/shared/config";

export function ModelVersionLink({ versionId }: { versionId: string }) {
  const models = useModelsQuery();
  const model = models.data?.find((item) =>
    item.versions.some((version) => version.model_version_id === versionId),
  );
  const champion = model?.versions.find((version) => version.alias === "champion");

  return (
    <Space wrap>
      {model ? (
        <Link to={ROUTES.modelVersionDetail(model.model_id, versionId)}>
          {versionId}
        </Link>
      ) : versionId}
      {champion ? (
        <Tag color={champion.model_version_id === versionId ? "green" : "orange"}>
          {champion.model_version_id === versionId ? "Current champion" : "Not current champion"}
        </Tag>
      ) : (
        <Typography.Text type="secondary">
          {models.isPending ? "Checking champion…" : "Current champion unavailable"}
        </Typography.Text>
      )}
    </Space>
  );
}
