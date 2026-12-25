import { Tag } from "antd";

import { useHealthQuery } from "../api/healthApi";

export function HealthTag() {
  const { data, isError, isPending } = useHealthQuery();

  if (isPending) {
    return <Tag>API checking...</Tag>;
  }

  if (isError || data?.status !== "ok") {
    return <Tag color="red">API offline</Tag>;
  }

  return <Tag color="green">API online</Tag>;
}
