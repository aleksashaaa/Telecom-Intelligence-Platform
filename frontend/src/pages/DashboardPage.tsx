import { Card, Col, Row, Statistic, Typography } from "antd";

const { Title, Paragraph } = Typography;

const metrics = [
  { title: "Customers", key: "customers" },
  { title: "High risk", key: "high-risk" },
  { title: "Last prediction run", key: "prediction-run" },
  { title: "Last ETL batch", key: "etl-batch" },
];

export default function DashboardPage() {
  return (
    <>
      <Title level={3}>Dashboard</Title>
      <Paragraph type="secondary">
        Summary widgets will be connected once the customers, prediction and ETL
        endpoints are available.
      </Paragraph>
      <Row gutter={[16, 16]}>
        {metrics.map((metric) => (
          <Col key={metric.key} xs={24} sm={12} lg={6}>
            <Card>
              <Statistic title={metric.title} value="—" />
            </Card>
          </Col>
        ))}
      </Row>
    </>
  );
}
