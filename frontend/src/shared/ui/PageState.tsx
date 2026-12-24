import type { ReactNode } from "react";
import { Alert, Button, Empty, Skeleton } from "antd";

import styles from "./PageState.module.scss";

interface PageStateProps {
  loading?: boolean;
  error?: string | null;
  empty?: boolean;
  emptyText?: string;
  onRetry?: () => void;
  children?: ReactNode;
}

export function PageState({
  loading,
  error,
  empty,
  emptyText = "No data yet",
  onRetry,
  children,
}: PageStateProps) {
  if (loading) {
    return (
      <div className={styles.pageState}>
        <Skeleton active paragraph={{ rows: 4 }} />
      </div>
    );
  }

  if (error) {
    return (
      <div className={styles.pageState}>
        <Alert
          type="error"
          showIcon
          message="Failed to load data"
          description={error}
          action={
            onRetry ? (
              <Button size="small" onClick={onRetry}>
                Retry
              </Button>
            ) : undefined
          }
        />
      </div>
    );
  }

  if (empty) {
    return (
      <div className={styles.pageState}>
        <Empty description={emptyText} />
      </div>
    );
  }

  return <>{children}</>;
}
