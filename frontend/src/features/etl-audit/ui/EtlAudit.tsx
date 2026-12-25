import { useState } from "react";
import { Button, Card, Descriptions, Input, Space, Table, Tag } from "antd";

import {
  useEtlIssuesQuery,
  useImportBatchesQuery,
  type EtlIssue,
  type ImportBatch,
} from "@/entities/etl";
import { UI_CONFIG } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";
import { ExpandButton, FullscreenModal, PageState } from "@/shared/ui";

const statusColors: Record<string, string> = {
  running: "blue",
  success: "green",
  partial: "orange",
  failed: "red",
};

function statusTag(status: string) {
  return <Tag color={statusColors[status]}>{status}</Tag>;
}

function timestamp(value: string | null) {
  return value ? formatDateTime(value) : "—";
}

function JsonDetails({ value }: { value: Record<string, unknown> }) {
  if (Object.keys(value).length === 0) return <>—</>;
  return (
    <pre
      style={{ margin: 0, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
    >
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function EtlAudit() {
  const [batchPage, setBatchPage] = useState(1);
  const [issuePage, setIssuePage] = useState(1);
  const [batchFilter, setBatchFilter] = useState("");
  const [issueType, setIssueType] = useState("");
  const [expandedTable, setExpandedTable] = useState<
    "batches" | "issues" | null
  >(null);
  const latest = useImportBatchesQuery(1);
  const batches = useImportBatchesQuery(batchPage);
  const issues = useEtlIssuesQuery(issuePage, batchFilter, issueType);
  const latestBatch = latest.data?.items[0];

  function filterByBatch(batchId: string) {
    setBatchFilter(batchId);
    setIssuePage(1);
  }

  function updateIssueType(value: string) {
    setIssueType(value);
    setIssuePage(1);
  }

  const batchesTable = (
    <Table<ImportBatch>
      rowKey="batch_id"
      dataSource={batches.data?.items ?? []}
      scroll={{ x: 900 }}
      locale={{ emptyText: "No imports recorded" }}
      pagination={{
        current: batchPage,
        pageSize: UI_CONFIG.defaultPageSize,
        total: batches.data?.total ?? 0,
        showSizeChanger: false,
        onChange: setBatchPage,
      }}
      columns={[
        { title: "Batch", dataIndex: "batch_id" },
        { title: "Status", dataIndex: "status", render: statusTag },
        { title: "Mode", dataIndex: "mode" },
        { title: "Started", dataIndex: "started_at", render: timestamp },
        { title: "Finished", dataIndex: "finished_at", render: timestamp },
        {
          title: "Issues",
          render: (_, batch) => (
            <Button
              type="link"
              onClick={() => {
                setIssueType("");
                filterByBatch(batch.batch_id);
                document.getElementById("etl-issues")?.scrollIntoView();
              }}
            >
              {batch.issue_count} issues
            </Button>
          ),
        },
      ]}
      expandable={{
        expandedRowRender: (batch) => (
          <Descriptions size="small" column={1}>
            <Descriptions.Item label="Source files">
              <JsonDetails value={batch.source_files} />
            </Descriptions.Item>
            <Descriptions.Item label="Row counts">
              <JsonDetails value={batch.row_counts} />
            </Descriptions.Item>
            <Descriptions.Item label="Notes">
              {batch.notes ?? "—"}
            </Descriptions.Item>
          </Descriptions>
        ),
      }}
    />
  );

  const issuesTable = (
    <Table<EtlIssue>
      rowKey="issue_id"
      dataSource={issues.data?.items ?? []}
      scroll={{ x: 900 }}
      locale={{ emptyText: "No matching issues" }}
      pagination={{
        current: issuePage,
        pageSize: UI_CONFIG.defaultPageSize,
        total: issues.data?.total ?? 0,
        showSizeChanger: false,
        onChange: setIssuePage,
      }}
      columns={[
        { title: "Type", dataIndex: "issue_type" },
        { title: "Batch", dataIndex: "batch_id" },
        {
          title: "Customer",
          dataIndex: "customer_id",
          render: (value: string | null) => value ?? "—",
        },
        {
          title: "Field",
          dataIndex: "field_name",
          render: (value: string | null) => value ?? "—",
        },
        { title: "Recorded", dataIndex: "created_at", render: timestamp },
      ]}
      expandable={{
        expandedRowRender: (issue) => (
          <Descriptions size="small" column={1}>
            <Descriptions.Item label="Source value">
              {issue.source_value ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Other value">
              {issue.other_value ?? "—"}
            </Descriptions.Item>
            <Descriptions.Item label="Details">
              <JsonDetails value={issue.details} />
            </Descriptions.Item>
          </Descriptions>
        ),
      }}
    />
  );

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <Card title="Latest customer import">
        <PageState
          loading={latest.isLoading}
          error={latest.error?.message}
          empty={latest.isSuccess && !latestBatch}
          emptyText="No imports recorded"
          onRetry={() => void latest.refetch()}
        >
          {latestBatch && (
            <Descriptions column={{ xs: 1, md: 2, xl: 3 }} size="small">
              <Descriptions.Item label="Status">
                {statusTag(latestBatch.status)}
              </Descriptions.Item>
              <Descriptions.Item label="Mode">
                {latestBatch.mode}
              </Descriptions.Item>
              <Descriptions.Item label="Recorded issues">
                {latestBatch.issue_count}
              </Descriptions.Item>
              <Descriptions.Item label="Started">
                {timestamp(latestBatch.started_at)}
              </Descriptions.Item>
              <Descriptions.Item label="Finished">
                {timestamp(latestBatch.finished_at)}
              </Descriptions.Item>
            </Descriptions>
          )}
        </PageState>
      </Card>

      <Card
        title="Import history"
        extra={
          <ExpandButton
            label="Open import history table fullscreen"
            onClick={() => setExpandedTable("batches")}
          />
        }
      >
        <PageState
          loading={batches.isLoading}
          error={batches.error?.message}
          onRetry={() => void batches.refetch()}
        >
          {batchesTable}
        </PageState>
      </Card>

      <div id="etl-issues">
        <Card
          title="Data quality issues"
          extra={
            <ExpandButton
              label="Open data quality issues table fullscreen"
              onClick={() => setExpandedTable("issues")}
            />
          }
        >
          <Space wrap style={{ marginBottom: 16 }}>
            <Input
              aria-label="Filter by batch ID"
              placeholder="Exact batch ID"
              allowClear
              value={batchFilter}
              onChange={(event) => filterByBatch(event.target.value)}
            />
            <Input
              aria-label="Filter by issue type"
              placeholder="Exact issue type"
              allowClear
              value={issueType}
              onChange={(event) => updateIssueType(event.target.value)}
            />
            <Button
              disabled={!batchFilter && !issueType}
              onClick={() => {
                setBatchFilter("");
                setIssueType("");
                setIssuePage(1);
              }}
            >
              Clear all
            </Button>
          </Space>
          <PageState
            loading={issues.isLoading}
            error={issues.error?.message}
            onRetry={() => void issues.refetch()}
          >
            {issuesTable}
          </PageState>
        </Card>
      </div>
      <FullscreenModal
        open={expandedTable === "batches"}
        title="Import history"
        onClose={() => setExpandedTable(null)}
      >
        <PageState
          loading={batches.isLoading}
          error={batches.error?.message}
          onRetry={() => void batches.refetch()}
        >
          {batchesTable}
        </PageState>
      </FullscreenModal>
      <FullscreenModal
        open={expandedTable === "issues"}
        title="Data quality issues"
        onClose={() => setExpandedTable(null)}
      >
        <PageState
          loading={issues.isLoading}
          error={issues.error?.message}
          onRetry={() => void issues.refetch()}
        >
          {issuesTable}
        </PageState>
      </FullscreenModal>
    </Space>
  );
}
