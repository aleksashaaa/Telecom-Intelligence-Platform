import { useEffect, useRef } from "react";

import { formatTime } from "@/shared/lib";

import styles from "./TimeSeriesChart.module.scss";

export interface TimeSeriesPoint {
  timestamp: string;
  value: number | null;
}

interface TimeSeriesChartProps {
  points: TimeSeriesPoint[];
  ariaLabel?: string;
  width?: number;
  height?: number;
}

export function TimeSeriesChart({
  points,
  ariaLabel = "Time series chart",
  width = 800,
  height = 260,
}: TimeSeriesChartProps) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const draw = () => {
      const measuredWidth = Math.round(canvas.getBoundingClientRect().width);
      const chartWidth = Math.max(measuredWidth || width, 1);
      const dpr = window.devicePixelRatio || 1;

      canvas.width = Math.round(chartWidth * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, chartWidth, height);

      const values = points.flatMap((p) => (p.value === null ? [] : [p.value]));
      if (!values.length) return;

      const computed = getComputedStyle(canvas);
      const strokeColor =
        computed.getPropertyValue("--color-primary").trim() || "#1677ff";
      const textColor =
        computed.getPropertyValue("--color-text-primary").trim() || "#1f2937";

      const min = Math.min(...values);
      const max = Math.max(...values);
      const plotTop = 20;
      const plotBottom = height - 30;

      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = 2;
      ctx.beginPath();

      let drawing = false;
      points.forEach((point, index) => {
        if (point.value === null) {
          drawing = false;
          return;
        }
        const x =
          40 + (index * (chartWidth - 60)) / Math.max(points.length - 1, 1);
        const y =
          plotTop +
          (max === min ? 0.5 : (max - point.value) / (max - min)) *
            (plotBottom - plotTop);
        if (drawing) {
          ctx.lineTo(x, y);
        } else {
          ctx.moveTo(x, y);
        }
        drawing = true;
      });

      ctx.stroke();
      ctx.fillStyle = textColor;
      ctx.font = "12px sans-serif";
      ctx.fillText(String(max), 2, 15);
      ctx.fillText(String(min), 2, plotBottom);
      ctx.textAlign = "left";
      ctx.fillText(formatTime(points[0].timestamp), 40, height - 5);
      ctx.textAlign = "right";
      ctx.fillText(
        formatTime(points[points.length - 1].timestamp),
        chartWidth - 20,
        height - 5,
      );
    };

    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [height, points, width]);

  return (
    <canvas
      ref={ref}
      width={width}
      height={height}
      style={{ height }}
      className={styles.canvas}
      aria-label={ariaLabel}
    />
  );
}
