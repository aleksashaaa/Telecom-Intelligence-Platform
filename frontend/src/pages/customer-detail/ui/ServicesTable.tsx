/**
 * Customer Services Table Component
 */

import { Card, Table, Tag } from "antd";

interface Service {
  service: {
    service_instance_id: string;
    monthly_price: string | null;
    ended_at: string | null;
  };
  product: {
    name: string;
    category: string;
  };
}

interface ServicesTableProps {
  services: Service[];
}

const display = (value: string | null | undefined) => value ?? "—";

export function ServicesTable({ services }: ServicesTableProps) {
  return (
    <Card title="Services">
      <Table
        rowKey={(row) => row.service.service_instance_id}
        dataSource={services}
        pagination={false}
        columns={[
          { title: "Product", render: (_, row) => row.product.name },
          { title: "Category", render: (_, row) => row.product.category },
          {
            title: "Monthly price",
            render: (_, row) => `$${display(row.service.monthly_price)}`,
          },
          {
            title: "Status",
            render: (_, row) =>
              row.service.ended_at ? (
                <Tag>Ended</Tag>
              ) : (
                <Tag color="green">Active</Tag>
              ),
          },
        ]}
      />
    </Card>
  );
}
