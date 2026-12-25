import { DashboardOutlined } from "@ant-design/icons";

import { DashboardSummary } from "@/features/dashboard-summary";
import { PageHeader } from "@/shared/ui";

export default function DashboardPage() {
  return (
    <>
      <PageHeader
        icon={<DashboardOutlined />}
        title="Dashboard"
        subtitle="Customer risks, network predictions, and recent activity."
      />
      <DashboardSummary />
    </>
  );
}
