import { Space, Tag, Typography } from "antd";

import type { FragmentWindowItem } from "@/entities/network";
import { formatTimeRange } from "@/shared/lib";

import styles from "./WindowTimeline.module.scss";

interface WindowTimelineProps {
  windows: FragmentWindowItem[];
  onSelect: (item: FragmentWindowItem) => void;
}

function getWindowStatus(
  item: FragmentWindowItem,
): "anomaly" | "normal" | "neutral" {
  if (!item.prediction) return "neutral";
  return item.prediction.is_anomaly ? "anomaly" : "normal";
}

export function WindowTimeline({ windows, onSelect }: WindowTimelineProps) {
  if (!windows.length) return null;

  const first = Math.min(
    ...windows.map((item) => Date.parse(item.fragment.start_time)),
  );
  const last = Math.max(
    ...windows.map((item) => Date.parse(item.fragment.end_time)),
  );
  const duration = Math.max(last - first, 1);

  return (
    <div aria-label="Window timeline" className={styles.timeline}>
      <Typography.Text type="secondary">
        Each row is one window. Overlapping windows remain separate.
      </Typography.Text>
      {windows.map((item) => {
        const startMs = Date.parse(item.fragment.start_time);
        const endMs = Date.parse(item.fragment.end_time);
        const left = ((startMs - first) / duration) * 100;
        const width = Math.max(((endMs - startMs) / duration) * 100, 0.5);

        return (
          <div key={item.fragment.fragment_id} className={styles.track}>
            <button
              type="button"
              className={styles.bar}
              data-status={getWindowStatus(item)}
              aria-label={`Window ${item.fragment.start_time}`}
              title={item.fragment.fragment_id}
              onClick={() => onSelect(item)}
              style={{ left: `${left}%`, width: `${width}%` }}
            />
          </div>
        );
      })}
      <Space className={styles.legend}>
        <Tag color="red">Anomaly</Tag>
        <Tag color="green">Normal</Tag>
        <Tag>Not analysed</Tag>
      </Space>
      <Typography.Paragraph type="secondary">
        {formatTimeRange(first, last)}
      </Typography.Paragraph>
    </div>
  );
}
