import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ConfigProvider, theme as antdTheme } from "antd";
import { Provider } from "react-redux";
import { RouterProvider } from "react-router-dom";

import { useTheme } from "@/shared/lib/useTheme";

import { store } from "./model/store";
import { router } from "./router";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const LIGHT_TOKENS = {
  colorPrimary: "#1677ff",
  colorBgBase: "#ffffff",
  colorBgLayout: "#f5f5f5",
  colorBgContainer: "#ffffff",
  colorBgElevated: "#ffffff",
  colorBgSpotlight: "#ffffff",
  colorBorder: "#e5e7eb",
  colorText: "#1f2937",
  colorTextSecondary: "#6b7280",
};

const DARK_TOKENS = {
  colorPrimary: "#4096ff",
  colorBgBase: "#141414",
  colorBgLayout: "#1f1f1f",
  colorBgContainer: "#262626",
  colorBgElevated: "#2d2d2d",
  colorBgSpotlight: "#2d2d2d",
  colorBorder: "#404040",
  colorText: "#f3f4f6",
  colorTextSecondary: "#d1d5db",
};

function AppContent() {
  const { isDark } = useTheme();

  return (
    <ConfigProvider
      theme={{
        algorithm: isDark
          ? antdTheme.darkAlgorithm
          : antdTheme.defaultAlgorithm,
        token: {
          ...(isDark ? DARK_TOKENS : LIGHT_TOKENS),
          borderRadius: 8,
          fontFamily:
            "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        },
        components: {
          Tooltip: {
            colorTextLightSolid: isDark ? "#f3f4f6" : "#1f2937",
          },
        },
      }}
    >
      <RouterProvider router={router} />
    </ConfigProvider>
  );
}

export default function App() {
  return (
    <Provider store={store}>
      <QueryClientProvider client={queryClient}>
        <AppContent />
      </QueryClientProvider>
    </Provider>
  );
}
