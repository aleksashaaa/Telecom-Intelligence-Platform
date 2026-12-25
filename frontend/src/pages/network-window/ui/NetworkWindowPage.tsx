import { useEffect, useState } from "react";
import { ApiOutlined } from "@ant-design/icons";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, Space } from "antd";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import {
  useNetworkFragmentDetailQuery,
  useNetworkFragmentSeriesQuery,
} from "@/entities/network";
import {
  isJobActive,
  isJobCompleted,
  usePredictionJobQuery,
  useStartPredictionJobMutation,
} from "@/entities/prediction-job";
import { NetworkWindowDetail } from "@/features/network-window-detail";
import { NETWORK_KPIS, ROUTES, UI_CONFIG, type NetworkKpi } from "@/shared/config";
import { PageHeader, PageState } from "@/shared/ui";

function readStoredJobs(): Record<string, string> {
  const stored = sessionStorage.getItem(UI_CONFIG.storageKeys.networkFragmentJobs);
  if (!stored) return {};

  try {
    const parsed: unknown = JSON.parse(stored);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return {};
    }
    return Object.fromEntries(
      Object.entries(parsed).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string",
      ),
    );
  } catch {
    return {};
  }
}

function getReturnPath(state: unknown): string {
  if (
    typeof state === "object" &&
    state !== null &&
    "returnTo" in state &&
    typeof state.returnTo === "string" &&
    state.returnTo.startsWith(ROUTES.network)
  ) {
    return state.returnTo;
  }
  return ROUTES.network;
}

export default function NetworkWindowPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const client = useQueryClient();
  const fragmentId = searchParams.get("fragment_id")?.trim() || undefined;
  const detail = useNetworkFragmentDetailQuery(fragmentId);
  const series = useNetworkFragmentSeriesQuery(
    fragmentId,
    Boolean(detail.data),
  );
  const [visibleKpis, setVisibleKpis] = useState<NetworkKpi[]>([
    ...NETWORK_KPIS,
  ]);
  const [jobs, setJobs] = useState<Record<string, string>>(readStoredJobs);
  const jobId = fragmentId ? jobs[fragmentId] : undefined;
  const job = usePredictionJobQuery(jobId);

  const startJob = useStartPredictionJobMutation(
    "network",
    (startedJob, targetId) => {
      if (!targetId) return;
      setJobs((current) => {
        const next = { ...current, [targetId]: startedJob.job_id };
        sessionStorage.setItem(
          UI_CONFIG.storageKeys.networkFragmentJobs,
          JSON.stringify(next),
        );
        return next;
      });
    },
  );

  useEffect(() => {
    if (!fragmentId || !isJobCompleted(job.data)) return;
    void client.invalidateQueries({ queryKey: ["network-windows"] });
    void client.invalidateQueries({
      queryKey: ["network-fragment", fragmentId],
    });
  }, [client, fragmentId, job.data]);

  const jobBusy = startJob.isPending || Boolean(jobId && isJobActive(job.data));

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <Link to={getReturnPath(location.state)}>Back to network windows</Link>
      <PageHeader
        icon={<ApiOutlined />}
        title="Network window"
        subtitle={fragmentId ?? "No window selected"}
      />
      {!fragmentId && (
        <Alert
          type="warning"
          title="No window selected"
          description="Open a window from the network table or timeline."
        />
      )}
      {fragmentId && (
        <PageState
          loading={detail.isLoading}
          error={detail.error?.message}
          onRetry={() => void detail.refetch()}
        >
          {detail.data && (
            <NetworkWindowDetail
              detail={detail.data}
              series={series.data}
              seriesLoading={series.isLoading}
              seriesError={series.error?.message}
              visibleKpis={visibleKpis}
              onVisibleKpisChange={setVisibleKpis}
              job={job.data}
              jobBusy={jobBusy}
              jobError={startJob.error?.message ?? job.error?.message}
              onRunAnalysis={() => startJob.mutate(fragmentId)}
            />
          )}
        </PageState>
      )}
    </Space>
  );
}
