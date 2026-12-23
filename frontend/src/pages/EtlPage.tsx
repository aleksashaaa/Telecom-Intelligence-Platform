import { Card, Empty, Typography } from "antd";

const { Title } = Typography;

export default function EtlPage() {
  return (
    <>
      <Title level={3}>ETL & Data Quality</Title>
      <Card>
        <Empty description="ETL batches and issues endpoints are not connected yet" />
      </Card>
    </>
  );
}
