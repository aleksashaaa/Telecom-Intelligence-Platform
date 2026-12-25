import type { ReactNode } from "react";
import { Typography } from "antd";

import styles from "./PageHeader.module.scss";

export interface PageHeaderProps {
  icon: ReactNode;
  title: ReactNode;
  subtitle?: ReactNode;
}

export function PageHeader({ icon, title, subtitle }: PageHeaderProps) {
  return (
    <div className={styles.header}>
      <div className={styles.titleRow}>
        <span className={styles.iconBadge} aria-hidden="true">
          {icon}
        </span>
        <Typography.Title level={3} className={styles.title}>
          {title}
        </Typography.Title>
      </div>
      {subtitle && (
        <Typography.Paragraph type="secondary" className={styles.subtitle}>
          {subtitle}
        </Typography.Paragraph>
      )}
    </div>
  );
}
