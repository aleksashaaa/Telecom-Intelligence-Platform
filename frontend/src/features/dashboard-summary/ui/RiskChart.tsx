import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { PieChart } from "echarts/charts";
import { TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

import type { DashboardSummary } from "@/entities/dashboard/model/dashboard";
import { formatPercent } from "@/shared/lib";

import styles from "./DashboardSummary.module.scss";

echarts.use([PieChart, TooltipComponent, CanvasRenderer]);

const levels = [
  ["Low", "#52c41a"],
  ["Medium", "#faad14"],
  ["High", "#ff4d4f"],
] as const;

export function RiskChart({ counts }: { counts: DashboardSummary["risk_counts"] }) {
  const ref = useRef<HTMLDivElement>(null);
  const { Low, Medium, High } = counts;
  const total = Low + Medium + High;

  useEffect(() => {
    if (!ref.current || total === 0) return;
    const chart = echarts.init(ref.current);
    chart.setOption({
      tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
      series: [{
        type: "pie",
        radius: "90%",
        label: { show: false },
        data: [
          { name: "Low", value: Low, itemStyle: { color: "#52c41a" } },
          { name: "Medium", value: Medium, itemStyle: { color: "#faad14" } },
          { name: "High", value: High, itemStyle: { color: "#ff4d4f" } },
        ],
      }],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [Low, Medium, High, total]);

  return (
    <div className={styles.riskChart}>
      {total > 0 ? (
        <div
          ref={ref}
          className={styles.pie}
          role="img"
          aria-label={`Risk distribution: Low ${Low}, Medium ${Medium}, High ${High}`}
        />
      ) : (
        <div className={styles.emptyPie}>No predictions</div>
      )}
      <div>
        {levels.map(([level, color]) => (
          <div key={level}>
            <span style={{ color }}>●</span> {level}: {counts[level]}
            {total > 0 && ` (${formatPercent(counts[level] / total)})`}
          </div>
        ))}
      </div>
    </div>
  );
}
