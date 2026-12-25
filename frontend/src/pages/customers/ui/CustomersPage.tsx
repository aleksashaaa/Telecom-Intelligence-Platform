import { TeamOutlined } from "@ant-design/icons";
import { Space } from "antd";

import { CustomerList } from "@/features/customer-list";
import { PageHeader } from "@/shared/ui";

export default function CustomersPage() {
  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <PageHeader icon={<TeamOutlined />} title="Customers" />
      <CustomerList />
    </Space>
  );
}
