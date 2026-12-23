import { Card, Empty, Typography } from "antd";

const { Title } = Typography;

export default function CustomersPage() {
  return (
    <>
      <Title level={3}>Customers</Title>
      <Card>
        <Empty description="Customers API is not connected yet" />
      </Card>
    </>
  );
}
