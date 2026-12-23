import { Card, Empty, Typography } from "antd";
import { useParams } from "react-router-dom";

const { Title } = Typography;

export default function CustomerDetailPage() {
  const { customerId } = useParams<{ customerId: string }>();

  return (
    <>
      <Title level={3}>Customer {customerId}</Title>
      <Card>
        <Empty description="Customer profile endpoint is not connected yet" />
      </Card>
    </>
  );
}
