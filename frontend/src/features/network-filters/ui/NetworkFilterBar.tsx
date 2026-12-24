import { Alert, Card, Input, Select, Space, Typography } from "antd";

import type { SourceFileItem } from "@/entities/network";
import { NETWORK_KPIS } from "@/shared/config";
import { formatTimeRange } from "@/shared/lib";

import styles from "./NetworkFilterBar.module.scss";

interface NetworkFilterBarProps {
  files: SourceFileItem[] | undefined;
  filesLoading: boolean;
  selectedFile: string | undefined;
  kpi: string;
  start: string;
  end: string;
  invalidRange: boolean;
  onFileChange: (value: string) => void;
  onKpiChange: (value: string) => void;
  onStartChange: (value: string) => void;
  onEndChange: (value: string) => void;
}

export function NetworkFilterBar({
  files,
  filesLoading,
  selectedFile,
  kpi,
  start,
  end,
  invalidRange,
  onFileChange,
  onKpiChange,
  onStartChange,
  onEndChange,
}: NetworkFilterBarProps) {
  const currentFile = files?.find((item) => item.file_path === selectedFile);

  return (
    <Card title="Select source and period">
      <Space wrap>
        <Select
          showSearch
          placeholder="Source file"
          className={styles.fileSelect}
          value={selectedFile}
          loading={filesLoading}
          options={files?.map((f) => ({
            value: f.file_path,
            label: `${f.scenario ?? f.file_path} · ${f.split} · ${f.n_windows} windows`,
          }))}
          onChange={onFileChange}
        />
        <Select
          aria-label="KPI"
          value={kpi}
          options={NETWORK_KPIS.map((value) => ({ value }))}
          onChange={onKpiChange}
        />
        <Input
          aria-label="Start time"
          type="datetime-local"
          value={start}
          onChange={(e) => onStartChange(e.target.value)}
        />
        <Input
          aria-label="End time"
          type="datetime-local"
          value={end}
          onChange={(e) => onEndChange(e.target.value)}
        />
      </Space>
      <Typography.Paragraph type="secondary" className={styles.hint}>
        Times use your local timezone. The interval includes the start and
        excludes the end.
      </Typography.Paragraph>
      {invalidRange && <Alert type="error" title="Start must be before end" />}
      {currentFile?.start_time && currentFile.end_time && (
        <Typography.Text>
          Available:{" "}
          {formatTimeRange(currentFile.start_time, currentFile.end_time)}
        </Typography.Text>
      )}
    </Card>
  );
}
