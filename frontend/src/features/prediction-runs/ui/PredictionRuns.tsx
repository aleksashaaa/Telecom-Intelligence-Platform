import { useState } from "react";
import { Button, Card, Select, Space, Table } from "antd";
import { Link } from "react-router-dom";

import {
  useModelsQuery,
  usePredictionRunsQuery,
  type PredictionRun,
  type PredictionRunSortField,
  type RunSortDirection,
} from "@/entities/model-registry";
import type { PredictionDomain } from "@/entities/prediction-job";
import { ROUTES, UI_CONFIG } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";
import { ExpandButton, FullscreenModal, PageState } from "@/shared/ui";

const RUN_STATUS_OPTIONS = ["running", "success", "partial", "failed"].map(
  (value) => ({ text: value, value }),
);

export function PredictionRuns() {
  const [domain, setDomain] = useState<PredictionDomain>("customers");
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<string>();
  const [modelVersionId, setModelVersionId] = useState<string>();
  const [sortBy, setSortBy] = useState<PredictionRunSortField>();
  const [sortOrder, setSortOrder] = useState<RunSortDirection>();
  const [tableExpanded, setTableExpanded] = useState(false);
  const models = useModelsQuery();
  const runs = usePredictionRunsQuery(domain, page, {
    status,
    model_version_id: modelVersionId,
    sort_by: sortBy,
    sort_order: sortOrder,
  });
  const sortOrderFor = (field: PredictionRunSortField) =>
    sortBy === field ? (sortOrder === "desc" ? "descend" : "ascend") : null;
  const modelIdByVersion = new Map<string, string>();
  for (const model of models.data ?? []) {
    for (const version of model.versions) {
      modelIdByVersion.set(version.model_version_id, model.model_id);
    }
  }
  const modelVersionOptions = (models.data ?? [])
    .filter((model) => model.domain === domain)
    .flatMap((model) =>
      model.versions.map((version) => ({
        text: version.model_version_id,
        value: version.model_version_id,
      })),
    );
  const hasActiveFilters = Boolean(status || modelVersionId);
  const clearFilters = () => {
    setStatus(undefined);
    setModelVersionId(undefined);
    setPage(1);
  };
  const runsTable = (
    <Table<PredictionRun>
      rowKey="run_id"
      dataSource={runs.data?.items ?? []}
      scroll={{ x: 850 }}
      locale={{ emptyText: "No prediction runs yet" }}
      onChange={(_, filters, sorter, extra) => {
        if (extra.action === "filter") {
          const selectedStatus = filters.status?.[0];
          const selectedModelVersion = filters.model_version_id?.[0];
          setStatus(
            typeof selectedStatus === "string" ? selectedStatus : undefined,
          );
          setModelVersionId(
            typeof selectedModelVersion === "string"
              ? selectedModelVersion
              : undefined,
          );
          setPage(1);
          return;
        }
        if (extra.action === "sort") {
          const activeSorter = Array.isArray(sorter) ? sorter[0] : sorter;
          const key = activeSorter?.columnKey;
          const field =
            key === "started_at" ||
            key === "model_version_id" ||
            key === "status" ||
            key === "total_inputs" ||
            key === "processed" ||
            key === "skipped" ||
            key === "failed"
              ? key
              : undefined;
          setSortBy(field);
          setSortOrder(
            activeSorter?.order === "descend"
              ? "desc"
              : activeSorter?.order === "ascend"
                ? "asc"
                : undefined,
          );
          setPage(1);
        }
      }}
      pagination={{
        current: page,
        pageSize: UI_CONFIG.defaultPageSize,
        showSizeChanger: false,
        total: runs.data?.total ?? 0,
        onChange: setPage,
      }}
      columns={[
        {
          title: "Started",
          dataIndex: "started_at",
          sorter: true,
          sortOrder: sortOrderFor("started_at"),
          render: formatDateTime,
        },
        {
          title: "Model version",
          dataIndex: "model_version_id",
          sorter: true,
          sortOrder: sortOrderFor("model_version_id"),
          filters: modelVersionOptions,
          filterSearch: true,
          filterMultiple: false,
          filteredValue: modelVersionId ? [modelVersionId] : null,
          render: (versionId: string) => {
            const modelId = modelIdByVersion.get(versionId);
            return modelId ? (
              <Link to={ROUTES.modelVersionDetail(modelId, versionId)}>
                {versionId}
              </Link>
            ) : (
              versionId
            );
          },
        },
        {
          title: "Status",
          dataIndex: "status",
          sorter: true,
          sortOrder: sortOrderFor("status"),
          filters: RUN_STATUS_OPTIONS,
          filterMultiple: false,
          filteredValue: status ? [status] : null,
        },
        {
          title: "Inputs",
          dataIndex: "total_inputs",
          sorter: true,
          sortOrder: sortOrderFor("total_inputs"),
        },
        {
          title: "Processed",
          dataIndex: "processed",
          sorter: true,
          sortOrder: sortOrderFor("processed"),
        },
        {
          title: "Skipped",
          dataIndex: "skipped",
          sorter: true,
          sortOrder: sortOrderFor("skipped"),
        },
        {
          title: "Failed",
          dataIndex: "failed",
          sorter: true,
          sortOrder: sortOrderFor("failed"),
        },
      ]}
    />
  );

  return (
    <>
      <Card
        title="Prediction runs"
        extra={
          <Space>
            <Select
              aria-label="Prediction run domain"
              value={domain}
              options={[
                { value: "customers", label: "Customers" },
                { value: "network", label: "Network" },
              ]}
              onChange={(value) => {
                setDomain(value);
                setStatus(undefined);
                setModelVersionId(undefined);
                setPage(1);
              }}
            />
            <Button onClick={clearFilters} disabled={!hasActiveFilters}>
              Clear all
            </Button>
            <ExpandButton
              label="Open prediction runs table fullscreen"
              onClick={() => setTableExpanded(true)}
            />
          </Space>
        }
      >
        <PageState
          loading={runs.isLoading}
          error={runs.error?.message}
          onRetry={() => void runs.refetch()}
        >
          {runsTable}
        </PageState>
      </Card>
      <FullscreenModal
        open={tableExpanded}
        title="Prediction runs"
        onClose={() => setTableExpanded(false)}
      >
        <PageState
          loading={runs.isLoading}
          error={runs.error?.message}
          onRetry={() => void runs.refetch()}
        >
          {runsTable}
        </PageState>
      </FullscreenModal>
    </>
  );
}
