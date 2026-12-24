import { useState } from "react";
import { Card, Input, Select, Space, Table, Tag, Typography } from "antd";
import { Link } from "react-router-dom";
import { useCustomersQuery, type Customer } from "@/entities/customer/api/customerApi";
import { ROUTES } from "@/shared/config";
import { formatPercent } from "@/shared/lib";
import { PageState } from "@/shared/ui";

export default function CustomersPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<string>();
  const [risk, setRisk] = useState<string>();
  const [contract, setContract] = useState("");
  const query = useCustomersQuery({ limit: 50, offset: (page - 1) * 50, search: search || undefined, status, risk_level: risk, contract_type: contract || undefined });
  return <Space direction="vertical" size="large" style={{ display: "flex" }}>
    <Typography.Title level={3}>Customers</Typography.Title>
    <Card><Space wrap>
      <Input.Search placeholder="Search customer ID" allowClear onSearch={(value) => { setSearch(value.trim()); setPage(1); }} style={{ width: 220 }} />
      <Select placeholder="Status" allowClear value={status} onChange={(value) => { setStatus(value); setPage(1); }} style={{ width: 150 }} options={["Joined", "Stayed", "Churned"].map((value) => ({ value }))} />
      <Select placeholder="Risk" allowClear value={risk} onChange={(value) => { setRisk(value); setPage(1); }} style={{ width: 130 }} options={["Low", "Medium", "High"].map((value) => ({ value }))} />
      <Input.Search placeholder="Contract type" allowClear onSearch={(value) => { setContract(value.trim()); setPage(1); }} style={{ width: 190 }} />
    </Space></Card>
    <Card><PageState loading={query.isLoading} error={query.error?.message} onRetry={() => void query.refetch()}>
      <Table<Customer> rowKey="customer_id" dataSource={query.data?.items ?? []} scroll={{ x: 700 }} pagination={{ current: page, pageSize: 50, total: query.data?.total ?? 0, showSizeChanger: false, onChange: setPage }} columns={[
        { title: "Customer ID", dataIndex: "customer_id", render: (id: string) => <Link to={ROUTES.customerDetail(encodeURIComponent(id))}>{id}</Link> },
        { title: "Status", dataIndex: "status", render: (value: string | null) => value ?? "—" },
        { title: "Contract", dataIndex: "contract_type" },
        { title: "Tenure (months)", dataIndex: "tenure_months" },
        { title: "Risk", dataIndex: "risk_level", render: (value: string | null) => value ? <Tag color={value === "High" ? "red" : value === "Medium" ? "orange" : "green"}>{value}</Tag> : "—" },
        { title: "Churn probability", dataIndex: "churn_probability", render: (value: string | null) => value === null ? "—" : formatPercent(Number(value)) },
      ]} />
    </PageState></Card>
  </Space>;
}
