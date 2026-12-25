import { useState } from "react";
import { Button, Card, InputNumber, Space, Table, Tag, Typography } from "antd";
import { Link } from "react-router-dom";
import {
  useCustomersQuery,
  type Customer,
  type CustomerSortField,
  type SortDirection,
} from "@/entities/customer/api/customerApi";
import { CustomerStatusTag } from "@/entities/customer/ui/CustomerStatusTag";
import { ROUTES } from "@/shared/config";
import { formatPercent } from "@/shared/lib";
import { ExpandButton, FullscreenModal, PageState } from "@/shared/ui";

import { CustomerFilters } from "./CustomerFilters";
import {
  CONTRACT_TYPE_OPTIONS,
  RISK_OPTIONS,
} from "./customerFilterOptions";

interface NumericRangeFilterProps {
  label: string;
  min?: number;
  max?: number;
  displaySuffix?: string;
  onApply: (min: number | undefined, max: number | undefined) => void;
  onClear: () => void;
}

function NumericRangeFilter({
  label,
  min,
  max,
  displaySuffix,
  onApply,
  onClear,
}: NumericRangeFilterProps) {
  const [draftMin, setDraftMin] = useState<number | null>(min ?? null);
  const [draftMax, setDraftMax] = useState<number | null>(max ?? null);

  const invalidRange =
    draftMin !== null && draftMax !== null && draftMin > draftMax;

  return (
    <Space direction="vertical" style={{ padding: 12, width: 220 }}>
      <Typography.Text>{label}</Typography.Text>
      <InputNumber
        aria-label={`${label} minimum`}
        placeholder="Minimum"
        min={0}
        max={displaySuffix ? 100 : undefined}
        precision={displaySuffix ? 2 : 0}
        value={draftMin}
        addonAfter={displaySuffix}
        onChange={(value) =>
          setDraftMin(typeof value === "number" ? value : null)
        }
        style={{ width: "100%" }}
      />
      <InputNumber
        aria-label={`${label} maximum`}
        placeholder="Maximum"
        min={0}
        max={displaySuffix ? 100 : undefined}
        precision={displaySuffix ? 2 : 0}
        value={draftMax}
        addonAfter={displaySuffix}
        onChange={(value) =>
          setDraftMax(typeof value === "number" ? value : null)
        }
        style={{ width: "100%" }}
      />
      {invalidRange && (
        <Typography.Text type="danger">
          Minimum must not exceed maximum
        </Typography.Text>
      )}
      <Space>
        <Button
          type="primary"
          disabled={invalidRange}
          onClick={() => onApply(draftMin ?? undefined, draftMax ?? undefined)}
        >
          Apply
        </Button>
        <Button
          onClick={() => {
            setDraftMin(null);
            setDraftMax(null);
            onClear();
          }}
        >
          Clear
        </Button>
      </Space>
    </Space>
  );
}

export function CustomerList() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<string>();
  const [risk, setRisk] = useState<string>();
  const [contract, setContract] = useState<string>();
  const [tenureMin, setTenureMin] = useState<number>();
  const [tenureMax, setTenureMax] = useState<number>();
  const [churnProbabilityMin, setChurnProbabilityMin] = useState<number>();
  const [churnProbabilityMax, setChurnProbabilityMax] = useState<number>();
  const [sortBy, setSortBy] = useState<CustomerSortField>();
  const [sortOrder, setSortOrder] = useState<SortDirection>();
  const [tableExpanded, setTableExpanded] = useState(false);
  const query = useCustomersQuery({
    limit: 50,
    offset: (page - 1) * 50,
    search: search || undefined,
    status,
    risk_level: risk,
    contract_type: contract,
    tenure_min: tenureMin,
    tenure_max: tenureMax,
    churn_probability_min: churnProbabilityMin,
    churn_probability_max: churnProbabilityMax,
    sort_by: sortBy,
    sort_order: sortOrder,
  });
  const sortOrderFor = (field: CustomerSortField) =>
    sortBy === field ? (sortOrder === "desc" ? "descend" : "ascend") : null;
  const clearAllFilters = () => {
    setSearch("");
    setStatus(undefined);
    setRisk(undefined);
    setContract(undefined);
    setTenureMin(undefined);
    setTenureMax(undefined);
    setChurnProbabilityMin(undefined);
    setChurnProbabilityMax(undefined);
    setPage(1);
  };
  const customersTable = (
    <Table<Customer>
      rowKey="customer_id"
      dataSource={query.data?.items ?? []}
      scroll={{ x: 900 }}
      onChange={(_, filters, sorter, extra) => {
        if (extra.action === "filter") {
          const contractFilter = filters.contract_type?.[0];
          const riskFilter = filters.risk_level?.[0];
          setContract(
            typeof contractFilter === "string" ? contractFilter : undefined,
          );
          setRisk(typeof riskFilter === "string" ? riskFilter : undefined);
          setPage(1);
          return;
        }
        if (extra.action === "sort") {
          const activeSorter = Array.isArray(sorter) ? sorter[0] : sorter;
          const key = activeSorter?.columnKey;
          const field =
            key === "contract_type" ||
            key === "tenure_months" ||
            key === "risk_level" ||
            key === "churn_probability"
              ? key
              : undefined;
          setSortBy(field);
          setSortOrder(
            activeSorter?.order === "descend"
              ? "desc"
              : activeSorter?.order === "ascend"
                ? "asc"
                : undefined,
          );
          setPage(1);
        }
      }}
      pagination={{
        current: page,
        pageSize: 50,
        total: query.data?.total ?? 0,
        showSizeChanger: false,
        onChange: setPage,
      }}
      columns={[
        {
          title: "Customer ID",
          dataIndex: "customer_id",
          render: (id: string) => (
            <Link to={ROUTES.customerDetail(encodeURIComponent(id))}>{id}</Link>
          ),
        },
        {
          title: "Status",
          dataIndex: "status",
          render: (value: string | null) => <CustomerStatusTag status={value} />,
        },
        {
          title: "Contract",
          dataIndex: "contract_type",
          sorter: true,
          sortOrder: sortOrderFor("contract_type"),
          filters: CONTRACT_TYPE_OPTIONS,
          filterMultiple: false,
          filteredValue: contract ? [contract] : null,
        },
        {
          title: "Tenure (months)",
          dataIndex: "tenure_months",
          sorter: true,
          sortOrder: sortOrderFor("tenure_months"),
          filteredValue:
            tenureMin !== undefined || tenureMax !== undefined
              ? [`${tenureMin ?? ""}:${tenureMax ?? ""}`]
              : null,
          filterDropdown: ({ confirm }) => (
            <NumericRangeFilter
              key={`${tenureMin ?? ""}:${tenureMax ?? ""}`}
              label="Tenure (months)"
              min={tenureMin}
              max={tenureMax}
              onApply={(min, max) => {
                setTenureMin(min);
                setTenureMax(max);
                setPage(1);
                confirm({ closeDropdown: true });
              }}
              onClear={() => {
                setTenureMin(undefined);
                setTenureMax(undefined);
                setPage(1);
                confirm({ closeDropdown: true });
              }}
            />
          ),
        },
        {
          title: "Risk",
          dataIndex: "risk_level",
          sorter: true,
          sortOrder: sortOrderFor("risk_level"),
          filters: RISK_OPTIONS,
          filterMultiple: false,
          filteredValue: risk ? [risk] : null,
          render: (value: string | null) =>
            value ? (
              <Tag
                color={
                  value === "High"
                    ? "red"
                    : value === "Medium"
                      ? "orange"
                      : "green"
                }
              >
                {value}
              </Tag>
            ) : (
              "—"
            ),
        },
        {
          title: "Churn probability",
          dataIndex: "churn_probability",
          sorter: true,
          sortOrder: sortOrderFor("churn_probability"),
          filteredValue:
            churnProbabilityMin !== undefined ||
            churnProbabilityMax !== undefined
              ? [
                  `${churnProbabilityMin ?? ""}:${churnProbabilityMax ?? ""}`,
                ]
              : null,
          filterDropdown: ({ confirm }) => (
            <NumericRangeFilter
              key={`${churnProbabilityMin ?? ""}:${churnProbabilityMax ?? ""}`}
              label="Churn probability"
              min={
                churnProbabilityMin === undefined
                  ? undefined
                  : churnProbabilityMin * 100
              }
              max={
                churnProbabilityMax === undefined
                  ? undefined
                  : churnProbabilityMax * 100
              }
              displaySuffix="%"
              onApply={(min, max) => {
                setChurnProbabilityMin(
                  min === undefined ? undefined : min / 100,
                );
                setChurnProbabilityMax(
                  max === undefined ? undefined : max / 100,
                );
                setPage(1);
                confirm({ closeDropdown: true });
              }}
              onClear={() => {
                setChurnProbabilityMin(undefined);
                setChurnProbabilityMax(undefined);
                setPage(1);
                confirm({ closeDropdown: true });
              }}
            />
          ),
          render: (value: string | null) =>
            value === null ? "—" : formatPercent(Number(value)),
        },
      ]}
    />
  );

  return (
    <Space direction="vertical" size="large" style={{ display: "flex" }}>
      <CustomerFilters
        values={{
          search,
          status,
          risk,
          contract,
          tenureMin,
          tenureMax,
          churnProbabilityMin,
          churnProbabilityMax,
        }}
        onSearch={(value) => {
          setSearch(value);
          setPage(1);
        }}
        onStatusChange={(value) => {
          setStatus(value);
          setPage(1);
        }}
        onRiskChange={(value) => {
          setRisk(value);
          setPage(1);
        }}
        onContractChange={(value) => {
          setContract(value);
          setPage(1);
        }}
        onClearAll={clearAllFilters}
      />
      <Card
        title="Customers"
        extra={
          <ExpandButton
            label="Open customers table fullscreen"
            onClick={() => setTableExpanded(true)}
          />
        }
      >
        <PageState
          loading={query.isLoading}
          error={query.error?.message}
          onRetry={() => void query.refetch()}
        >
          {customersTable}
        </PageState>
      </Card>
      <FullscreenModal
        open={tableExpanded}
        title="Customers"
        onClose={() => setTableExpanded(false)}
      >
        <PageState
          loading={query.isLoading}
          error={query.error?.message}
          onRetry={() => void query.refetch()}
        >
          {customersTable}
        </PageState>
      </FullscreenModal>
    </Space>
  );
}
