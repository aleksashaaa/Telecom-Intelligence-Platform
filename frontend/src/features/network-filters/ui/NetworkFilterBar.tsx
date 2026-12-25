import { InfoCircleOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Select,
  Space,
  Tooltip,
  Typography,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";

import type { SourceFileItem } from "@/entities/network";
import { formatTimeRange } from "@/shared/lib";

import styles from "./NetworkFilterBar.module.scss";

const { RangePicker } = DatePicker;

function AvailableRange({ range }: { range: string }) {
  return (
    <Tooltip
      color="#1677ff"
      title={
        <span>
          Available data period: {range}. Choose start and end inside this
          interval.
        </span>
      }
      styles={{ container: { color: "#ffffff" } }}
    >
      <span className={styles.availableRange} tabIndex={0}>
        <InfoCircleOutlined aria-hidden="true" />
        <span>Available: {range}</span>
      </span>
    </Tooltip>
  );
}

interface NetworkFilterBarProps {
  files: SourceFileItem[] | undefined;
  filesLoading: boolean;
  selectedFile: string | undefined;
  start: string;
  end: string;
  invalidRange: boolean;
  onFileChange: (value: string) => void;
  onRangeChange: (start: string, end: string) => void;
  onClear: () => void;
}

export function NetworkFilterBar({
  files,
  filesLoading,
  selectedFile,
  start,
  end,
  invalidRange,
  onFileChange,
  onRangeChange,
  onClear,
}: NetworkFilterBarProps) {
  const currentFile = files?.find((item) => item.file_path === selectedFile);
  const hasActiveFilters = Boolean(selectedFile || start || end);
  const availableStart = currentFile?.start_time
    ? dayjs(currentFile.start_time)
    : undefined;
  const availableEnd = currentFile?.end_time
    ? dayjs(currentFile.end_time)
    : undefined;
  const availableRange =
    currentFile?.start_time && currentFile.end_time
      ? formatTimeRange(currentFile.start_time, currentFile.end_time)
      : undefined;
  const pickerValue: [Dayjs | null, Dayjs | null] | null =
    start || end
      ? [start ? dayjs(start) : null, end ? dayjs(end) : null]
      : null;

  const disabledDate = (current: Dayjs) =>
    Boolean(
      (availableStart && current.isBefore(availableStart, "day")) ||
      (availableEnd && current.isAfter(availableEnd, "day")),
    );

  return (
    <Card title="Select source and period">
      <Space wrap>
        <Select
          showSearch
          placeholder="Source file"
          className={styles.fileSelect}
          value={selectedFile}
          loading={filesLoading}
          options={files?.map((file) => {
            const name = file.file_path
              .replaceAll("\\", "/")
              .replace(/\/(?:processed\/)?chunked\.jsonl$/, "")
              .split("/")
              .join(" / ");
            return {
              value: file.file_path,
              label: `${name} · ${file.n_windows} windows`,
            };
          })}
          onChange={onFileChange}
        />
        <RangePicker
          aria-label="Start and end time"
          className={styles.dateRange}
          showTime={{ format: "h:mm:ss A" }}
          format="YYYY-MM-DD h:mm:ss A"
          placeholder={["Start time", "End time"]}
          value={pickerValue}
          disabledDate={disabledDate}
          onChange={(dates) => {
            onRangeChange(
              dates?.[0]?.format("YYYY-MM-DDTHH:mm:ss") ?? "",
              dates?.[1]?.format("YYYY-MM-DDTHH:mm:ss") ?? "",
            );
          }}
          renderExtraFooter={() =>
            availableRange ? <AvailableRange range={availableRange} /> : null
          }
        />
        <Button onClick={onClear} disabled={!hasActiveFilters}>
          Clear all
        </Button>
      </Space>
      <Typography.Paragraph type="secondary" className={styles.hint}>
        Times use your local timezone. The interval includes the start and
        excludes the end.
      </Typography.Paragraph>
      {invalidRange && <Alert type="error" title="Start must be before end" />}
      {availableRange && <AvailableRange range={availableRange} />}
    </Card>
  );
}
