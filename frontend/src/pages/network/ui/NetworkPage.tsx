import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Card, Pagination, Space, Table, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  PredictionStatusTag,
  fetchFragmentDetail,
  useNetworkFilesQuery,
  useNetworkFragmentsQuery,
  useNetworkSeriesQuery,
  type FragmentWindowItem,
} from "@/entities/network";
import {
  isJobActive,
  isJobCompleted,
  usePredictionJobQuery,
  useStartPredictionJobMutation,
} from "@/entities/prediction-job";
import { NetworkFilterBar } from "@/features/network-filters";
import { NetworkWindowDetail } from "@/features/network-window-detail";
import { WindowTimeline } from "@/features/window-timeline";
import { NETWORK_KPIS, UI_CONFIG } from "@/shared/config";
import { formatDateTime } from "@/shared/lib";

import styles from "./NetworkPage.module.scss";

const WINDOW_COLUMNS: ColumnsType<FragmentWindowItem> = [
  {
    title: "Start",
    render: (_, row) => formatDateTime(row.fragment.start_time),
  },
  { title: "End", render: (_, row) => formatDateTime(row.fragment.end_time) },
  {
    title: "Prediction",
    render: (_, row) => <PredictionStatusTag prediction={row.prediction} />,
  },
  { title: "Score", render: (_, row) => row.prediction?.anomaly_score ?? "—" },
];

export default function NetworkPage() {
  const client = useQueryClient();
  const [file, setFile] = useState<string>();
  const [kpi, setKpi] = useState<string>(NETWORK_KPIS[0]);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<FragmentWindowItem>();
  const [refreshError, setRefreshError] = useState<string>();
  const [jobs, setJobs] = useState<Record<string, string>>(() => {
    try {
      return JSON.parse(
        sessionStorage.getItem(UI_CONFIG.storageKeys.networkFragmentJobs) ??
          "{}",
      );
    } catch {
      return {};
    }
  });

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

  const selectedId = selected?.fragment.fragment_id;
  const series = useNetworkSeriesQuery(selectedId, kpi);
  const jobId = selectedId ? jobs[selectedId] : undefined;
  const job = usePredictionJobQuery(jobId);

  const startJob = useStartPredictionJobMutation(
    "network",
    (data, fragmentId) => {
      if (!fragmentId) return;
      setJobs((previous) => {
        const next = { ...previous, [fragmentId]: data.job_id };
        sessionStorage.setItem(
          UI_CONFIG.storageKeys.networkFragmentJobs,
          JSON.stringify(next),
        );
        return next;
      });
    },
  );

  useEffect(() => {
    if (!isJobCompleted(job.data) || !selectedId) return;
    void client.invalidateQueries({ queryKey: ["network-windows"] });
    void fetchFragmentDetail(selectedId)
      .then((detail) => {
        setRefreshError(undefined);
        setSelected((current) =>
          current?.fragment.fragment_id === selectedId
            ? { ...current, prediction: detail.prediction }
            : current,
        );
      })
      .catch((error: Error) => setRefreshError(error.message));
  }, [job.data, selectedId, client]);

  const busy = startJob.isPending || Boolean(jobId && isJobActive(job.data));

  return (
    <Space direction="vertical" size="large" className={styles.pageStack}>
      <Typography.Title level={3}>Network monitoring</Typography.Title>
      {files.error && <Alert type="error" title={files.error.message} />}
      <NetworkFilterBar
        files={files.data}
        filesLoading={files.isLoading}
        selectedFile={file}
        kpi={kpi}
        start={start}
        end={end}
        invalidRange={invalidRange}
        onFileChange={(value) => {
          setFile(value);
          setPage(1);
          setSelected(undefined);
        }}
        onKpiChange={setKpi}
        onStartChange={(value) => {
          setStart(value);
          setPage(1);
        }}
        onEndChange={(value) => {
          setEnd(value);
          setPage(1);
        }}
      />
      {windows.error && <Alert type="error" title={windows.error.message} />}
      {file && (
        <Card title="Windows">
          <WindowTimeline
            windows={windows.data?.items ?? []}
            onSelect={setSelected}
          />
          <Table
            rowKey={(row) => row.fragment.fragment_id}
            dataSource={windows.data?.items ?? []}
            loading={windows.isLoading}
            pagination={false}
            onRow={(row) => ({ onClick: () => setSelected(row) })}
            columns={WINDOW_COLUMNS}
          />
          <Pagination
            className={styles.pagination}
            current={page}
            pageSize={UI_CONFIG.defaultPageSize}
            total={windows.data?.total ?? 0}
            onChange={setPage}
            showSizeChanger={false}
          />
        </Card>
      )}
      {selected && (
        <NetworkWindowDetail
          windowItem={selected}
          kpi={kpi}
          busy={busy}
          job={job.data}
          points={series.data?.points}
          seriesLoading={series.isLoading}
          errors={[
            startJob.error?.message,
            job.error?.message,
            series.error?.message,
            refreshError,
          ]}
          onRunAnalysis={() => selectedId && startJob.mutate(selectedId)}
        />
      )}
    </Space>
  );
}
