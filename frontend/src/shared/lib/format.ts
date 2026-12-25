export function formatDateTime(value: string | number | Date): string {
  return new Date(value).toLocaleString();
}

export function formatTime(value: string | number | Date): string {
  return new Date(value).toLocaleTimeString();
}

export function formatTimeRange(
  start: string | number | Date,
  end: string | number | Date,
): string {
  return `${formatDateTime(start)} — ${formatDateTime(end)}`;
}

export function formatPercent(value: number, fractionDigits = 1): string {
  return `${(value * 100).toFixed(fractionDigits)}%`;
}
