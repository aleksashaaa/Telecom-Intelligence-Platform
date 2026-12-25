import { Tag } from "antd";

export function CustomerStatusTag({ status }: { status: string | null | undefined }) {
  if (!status) return <>—</>;
  const colors: Record<string, string> = { Joined: "blue", Stayed: "green", Churned: "red" };
  return <Tag color={colors[status]}>{status}</Tag>;
}
