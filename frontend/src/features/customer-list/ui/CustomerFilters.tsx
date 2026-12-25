import { useState } from "react";
import { Button, Card, Input, Select, Space } from "antd";

import {
  CONTRACT_TYPE_OPTIONS,
  RISK_OPTIONS,
} from "./customerFilterOptions";
import styles from "./CustomerFilters.module.scss";

export interface CustomerFiltersValues {
  search: string;
  status?: string;
  risk?: string;
  contract?: string;
  tenureMin?: number;
  tenureMax?: number;
  churnProbabilityMin?: number;
  churnProbabilityMax?: number;
}

interface CustomerFiltersProps {
  values: CustomerFiltersValues;
  onSearch: (value: string) => void;
  onStatusChange: (value: string | undefined) => void;
  onRiskChange: (value: string | undefined) => void;
  onContractChange: (value: string | undefined) => void;
  onClearAll: () => void;
}

const STATUS_OPTIONS = ["Joined", "Stayed", "Churned"].map((value) => ({
  value,
}));

export function CustomerFilters({
  values,
  onSearch,
  onStatusChange,
  onRiskChange,
  onContractChange,
  onClearAll,
}: CustomerFiltersProps) {
  const [searchText, setSearchText] = useState(values.search);
  const hasActiveFilters = Boolean(
    searchText ||
    values.search ||
    values.status ||
    values.risk ||
    values.contract ||
    values.tenureMin !== undefined ||
    values.tenureMax !== undefined ||
    values.churnProbabilityMin !== undefined ||
    values.churnProbabilityMax !== undefined,
  );

  const clearAll = () => {
    setSearchText("");
    onClearAll();
  };

  return (
    <Card>
      <Space wrap>
        <Input.Search
          placeholder="Search customer ID"
          allowClear
          value={searchText}
          onChange={(event) => setSearchText(event.target.value)}
          onSearch={(value) => onSearch(value.trim())}
          className={styles.search}
        />
        <Select
          placeholder="Status"
          allowClear
          value={values.status}
          onChange={onStatusChange}
          className={styles.status}
          options={STATUS_OPTIONS}
        />
        <Select
          placeholder="Risk"
          allowClear
          value={values.risk}
          onChange={onRiskChange}
          className={styles.risk}
          options={RISK_OPTIONS}
        />
        <Select
          placeholder="Contract type"
          allowClear
          value={values.contract}
          onChange={onContractChange}
          className={styles.contract}
          options={CONTRACT_TYPE_OPTIONS}
        />
        <Button onClick={clearAll} disabled={!hasActiveFilters}>
          Clear all
        </Button>
      </Space>
    </Card>
  );
}
