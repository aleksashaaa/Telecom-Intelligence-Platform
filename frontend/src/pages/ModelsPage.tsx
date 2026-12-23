import { Card, Empty, Typography } from "antd";

const { Title } = Typography;

export default function ModelsPage() {
  return (
    <>
      <Title level={3}>Models & Runs</Title>
      <Card>
        <Empty description="Model registry and prediction runs endpoints are not connected yet" />
      </Card>
    </>
  );
}
