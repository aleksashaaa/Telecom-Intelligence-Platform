import { DatabaseOutlined } from "@ant-design/icons";

import { EtlAudit } from "@/features/etl-audit";
import { PageHeader } from "@/shared/ui";

export default function EtlPage() {
  return (
    <>
      <PageHeader icon={<DatabaseOutlined />} title="ETL & Data Quality" />
      <EtlAudit />
    </>
  );
}
