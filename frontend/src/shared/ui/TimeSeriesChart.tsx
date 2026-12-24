import { useEffect, useRef } from "react";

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
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const values = points.flatMap((p) => (p.value === null ? [] : [p.value]));
    if (!values.length) return;

    const computed = getComputedStyle(canvas);
    const strokeColor = computed.getPropertyValue("--color-primary").trim() || "#1677ff";
    const textColor = computed.getPropertyValue("--color-text-primary").trim() || "#1f2937";

    const min = Math.min(...values);
    const max = Math.max(...values);

    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 2;
    ctx.beginPath();

    let drawing = false;
    points.forEach((point, index) => {
      if (point.value === null) {
        drawing = false;
        return;
      }
      const x = 40 + (index * (canvas.width - 60)) / Math.max(points.length - 1, 1);
      const y =
        20 + (max === min ? 0.5 : (max - point.value) / (max - min)) * (canvas.height - 55);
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
    ctx.fillText(String(min), 2, canvas.height - 5);
  }, [points]);

  return (
    <canvas
      ref={ref}
      width={width}
      height={height}
      className={styles.canvas}
      aria-label={ariaLabel}
    />
  );
}
