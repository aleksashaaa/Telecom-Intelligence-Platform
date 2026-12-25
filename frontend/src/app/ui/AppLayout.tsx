import { Suspense } from "react";
import {
  DashboardOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  ApiOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { Button, Layout, Menu, type MenuProps } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { HealthTag } from "@/entities/health";
import { ROUTES } from "@/shared/config";
import { useTheme } from "@/shared/lib/useTheme";
import { PageState, ThemeToggle } from "@/shared/ui";

import { useAppDispatch, useAppSelector } from "../model/hooks";
import { toggleSidebar } from "../model/uiSlice";
import styles from "./AppLayout.module.scss";

const { Header, Sider, Content } = Layout;

const menuItems: MenuProps["items"] = [
  { key: ROUTES.dashboard, icon: <DashboardOutlined />, label: "Dashboard" },
  { key: ROUTES.customers, icon: <TeamOutlined />, label: "Customers" },
  { key: ROUTES.network, icon: <ApiOutlined />, label: "Network" },
  { key: ROUTES.models, icon: <ExperimentOutlined />, label: "Models & Runs" },
  { key: ROUTES.etl, icon: <DatabaseOutlined />, label: "ETL & Data Quality" },
];

export function AppLayout() {
  const collapsed = useAppSelector((state) => state.ui.sidebarCollapsed);
  const dispatch = useAppDispatch();
  const location = useLocation();
  const navigate = useNavigate();
  const { theme } = useTheme();

  const selectedKey = menuItems
    ?.map((item) => String(item?.key))
    .find((key) =>
      key === ROUTES.dashboard
        ? location.pathname === key
        : location.pathname === key || location.pathname.startsWith(`${key}/`),
    );

  return (
    <Layout className={styles.root}>
      <Sider
        className={styles.sider}
        theme={theme}
        width={220}
        collapsedWidth={64}
        collapsed={collapsed}
        trigger={null}
      >
        <div className={styles.brand}>
          {collapsed ? "TI" : "Telecom Intelligence"}
        </div>
        <Menu
          mode="inline"
          selectedKeys={selectedKey ? [selectedKey] : []}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header className={styles.header}>
          <Button
            type="text"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => dispatch(toggleSidebar())}
          />
          <div className={styles.headerRight}>
            <ThemeToggle />
            <HealthTag />
          </div>
        </Header>
        <Content className={styles.content}>
          <Suspense fallback={<PageState loading />}>
            <Outlet />
          </Suspense>
        </Content>
      </Layout>
    </Layout>
  );
}
