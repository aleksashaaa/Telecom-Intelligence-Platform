import { Space, Tag, Tooltip, Typography } from "antd";

import type { FragmentWindowItem } from "@/entities/network";
import { formatDateTime, formatTimeRange } from "@/shared/lib";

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
  const ticks = Array.from({ length: 5 }, (_, index) => {
    const ratio = index / 4;
    return {
      ratio,
      label: formatDateTime(first + duration * ratio),
    };
  });

  return (
    <div aria-label="Window timeline" className={styles.timeline}>
      <Typography.Text type="secondary">
        Each row is one window. Overlapping windows remain separate.
      </Typography.Text>
      <div className={styles.tracks}>
        {windows.map((item) => {
          const startMs = Date.parse(item.fragment.start_time);
          const endMs = Date.parse(item.fragment.end_time);
          const left = ((startMs - first) / duration) * 100;
          const width = Math.max(((endMs - startMs) / duration) * 100, 0.5);
          const interval = formatTimeRange(
            item.fragment.start_time,
            item.fragment.end_time,
          );

          return (
            <div key={item.fragment.fragment_id} className={styles.track}>
              <Tooltip title={interval}>
                <button
                  type="button"
                  className={styles.bar}
                  data-status={getWindowStatus(item)}
                  aria-label={`Window ${interval}`}
                  onClick={() => onSelect(item)}
                  style={{ left: `${left}%`, width: `${width}%` }}
                />
              </Tooltip>
            </div>
          );
        })}
      </div>
      <div className={styles.axis} aria-hidden="true">
        {ticks.map((tick, index) => (
          <span
            key={tick.ratio}
            className={[
              styles.tick,
              index === 0 ? styles.tickStart : "",
              index === ticks.length - 1 ? styles.tickEnd : "",
            ]
              .filter(Boolean)
              .join(" ")}
            style={{ left: `${tick.ratio * 100}%` }}
          >
            {tick.label}
          </span>
        ))}
      </div>
      <Space className={styles.legend}>
        <Tag color="red">Anomaly</Tag>
        <Tag color="green">Normal</Tag>
        <Tag>Not analysed</Tag>
      </Space>
    </div>
  );
}
