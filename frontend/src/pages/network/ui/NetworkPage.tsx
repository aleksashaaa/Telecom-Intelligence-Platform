import { useCallback, useEffect, useRef, useState } from "react";
import { ApiOutlined } from "@ant-design/icons";
import { Alert, Collapse, Pagination, Space, Table, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import {
  PredictionStatusTag,
  useNetworkFilesQuery,
  useNetworkFragmentsQuery,
  type FragmentWindowItem,
  type SourceFileItem,
} from "@/entities/network";
import { NetworkFilterBar } from "@/features/network-filters";
import { WindowTimeline } from "@/features/window-timeline";
import { ROUTES, UI_CONFIG } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";
import { ExpandButton, FullscreenModal, PageHeader } from "@/shared/ui";

import styles from "./NetworkPage.module.scss";

function getSingleDayRange(fileItem: SourceFileItem | undefined) {
  if (!fileItem?.start_time || !fileItem.end_time) {
    return { start: null, end: null };
  }
  const start = dayjs(fileItem.start_time);
  const end = dayjs(fileItem.end_time);
  if (!start.isSame(end, "day")) {
    return { start: null, end: null };
  }
  return {
    start: start.format("YYYY-MM-DDTHH:mm:ss"),
    end: end.format("YYYY-MM-DDTHH:mm:ss"),
  };
}


export default function NetworkPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [expandedPanels, setExpandedPanels] = useState(["window-table"]);
  const [tableExpanded, setTableExpanded] = useState(false);
  const autoFilledFile = useRef<string | null>(null);

  const file = searchParams.get("file") || undefined;
  const start = searchParams.get("start") ?? "";
  const end = searchParams.get("end") ?? "";
  const requestedPage = Number(searchParams.get("page"));
  const page =
    Number.isInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;

  const updateSearchParams = useCallback(
    (updates: Record<string, string | number | null>) => {
      setSearchParams(
        (current) => {
          const next = new URLSearchParams(current);
          for (const [key, value] of Object.entries(updates)) {
            if (value === null || value === "") {
              next.delete(key);
            } else {
              next.set(key, String(value));
            }
          }
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  const startDate = start ? new Date(start) : null;
  const endDate = end ? new Date(end) : null;
  const invalidRange = Boolean(
    (startDate && Number.isNaN(startDate.getTime())) ||
    (endDate && Number.isNaN(endDate.getTime())) ||
    (startDate && endDate && startDate >= endDate),
  );

  const files = useNetworkFilesQuery();
  const windows = useNetworkFragmentsQuery({
    filePath: file,
    page,
    startTime: startDate?.toISOString(),
    endTime: endDate?.toISOString(),
    enabled: Boolean(file) && !invalidRange,
  });

  useEffect(() => {
    if (!file || start || end || !files.data) return;
    if (autoFilledFile.current === file) return;
    const currentFile = files.data.find((item) => item.file_path === file);
    const range = getSingleDayRange(currentFile);
    if (!range.start || !range.end) return;
    autoFilledFile.current = file;
    updateSearchParams({ start: range.start, end: range.end });
  }, [end, file, files.data, start, updateSearchParams]);

  const openWindow = (item: FragmentWindowItem) => {
    navigate(ROUTES.networkWindowDetail(item.fragment.fragment_id), {
      state: { returnTo: `${location.pathname}${location.search}` },
    });
  };

  const windowColumns: ColumnsType<FragmentWindowItem> = [
  {
    title: "Time interval",
    render: (_, row) => (
      <Space direction="vertical" size={0}>
        <Link
          to={ROUTES.networkWindowDetail(row.fragment.fragment_id)}
          state={{ returnTo: `${location.pathname}${location.search}` }}
          onClick={(event) => event.stopPropagation()}
          onKeyDown={(event) => event.stopPropagation()}
        >
          {formatDateTime(row.fragment.start_time)}
        </Link>
        <Typography.Text type="secondary">
          to {formatDateTime(row.fragment.end_time)}
        </Typography.Text>
      </Space>
    ),
  },
  {
    title: "Prediction",
    render: (_, row) => <PredictionStatusTag prediction={row.prediction} />,
  },
  { title: "Score", render: (_, row) => row.prediction?.anomaly_score ?? "—" },
];


  const windowsTable = (
    <>
      <Table
        className={styles.windowTable}
        rowKey={(row) => row.fragment.fragment_id}
        dataSource={windows.data?.items ?? []}
        loading={windows.isLoading}
        pagination={false}
        onRow={(row) => ({
          tabIndex: 0,
          onClick: () => openWindow(row),
          onKeyDown: (event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              openWindow(row);
            }
          },
        })}
        columns={windowColumns}
      />
      <Pagination
        className={styles.pagination}
        current={page}
        pageSize={UI_CONFIG.defaultPageSize}
        total={windows.data?.total ?? 0}
        onChange={(nextPage) =>
          updateSearchParams({
            page: nextPage === 1 ? null : nextPage,
          })
        }
        showSizeChanger={false}
      />
    </>
  );

  return (
    <Space direction="vertical" size="large" className={styles.pageStack}>
      <PageHeader icon={<ApiOutlined />} title="Network monitoring" />
      {files.error && <Alert type="error" title={files.error.message} />}
      <NetworkFilterBar
        files={files.data}
        filesLoading={files.isLoading}
        selectedFile={file}
        start={start}
        end={end}
        invalidRange={invalidRange}
        onFileChange={(value) => {
          const selectedFile = files.data?.find(
            (item) => item.file_path === value,
          );
          const range = getSingleDayRange(selectedFile);
          autoFilledFile.current = range.start && range.end ? value : null;
          updateSearchParams({
            file: value,
            page: null,
            ...range,
          });
        }}
        onRangeChange={(nextStart, nextEnd) => {
          updateSearchParams({
            start: nextStart,
            end: nextEnd,
            page: null,
          });
        }}
        onClear={() => {
          autoFilledFile.current = null;
          updateSearchParams({
            file: null,
            start: null,
            end: null,
            page: null,
          });
        }}
      />
      {windows.error && <Alert type="error" title={windows.error.message} />}
      {file && (
        <Collapse
          activeKey={expandedPanels}
          onChange={(keys) =>
            setExpandedPanels(
              Array.isArray(keys) ? keys.map(String) : [String(keys)],
            )
          }
          items={[
            {
              key: "timeline",
              label: `Timeline overview · page ${page} (${windows.data?.items.length ?? 0} windows)`,
              children: (
                <WindowTimeline
                  windows={windows.data?.items ?? []}
                  onSelect={openWindow}
                />
              ),
            },
            {
              key: "window-table",
              label: `Windows · ${windows.data?.total ?? 0} total`,
              children: (
                <>
                  <Space
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                    }}
                  >
                    <Typography.Paragraph type="secondary">
                      Ordered by time. Select a row to open its metrics.
                    </Typography.Paragraph>
                    <ExpandButton
                      label="Open windows table fullscreen"
                      onClick={() => setTableExpanded(true)}
                    />
                  </Space>
                  {windowsTable}
                </>
              ),
            },
          ]}
        />
      )}
      <FullscreenModal
        open={tableExpanded}
        title={`Windows · ${windows.data?.total ?? 0} total`}
        onClose={() => setTableExpanded(false)}
      >
        {windowsTable}
      </FullscreenModal>
    </Space>
  );
}
