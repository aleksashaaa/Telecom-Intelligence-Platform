/**
 * Customer Services Table Component
 */

import { useState } from "react";
import { Card, Table, Tag } from "antd";

import type { CustomerDetail } from "@/entities/customer/api/customerApi";
import { ExpandButton, FullscreenModal } from "@/shared/ui";

type ServicesTableProps = Pick<CustomerDetail, "services">;

const display = (value: string | null | undefined) => value ?? "—";

export function ServicesTable({ services }: ServicesTableProps) {
  const [tableExpanded, setTableExpanded] = useState(false);
  const servicesTable = (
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
  );

  return (
    <>
      <Card
        title="Services"
        extra={
          <ExpandButton
            label="Open services table fullscreen"
            onClick={() => setTableExpanded(true)}
          />
        }
      >
        {servicesTable}
      </Card>
      <FullscreenModal
        open={tableExpanded}
        title="Services"
        onClose={() => setTableExpanded(false)}
      >
        {servicesTable}
      </FullscreenModal>
    </>
  );
}
