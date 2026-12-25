/**
 * Theme Toggle Component
 * 
 * Button for switching between light and dark themes
 */

import { MoonOutlined, SunOutlined } from "@ant-design/icons";
import { Button, Tooltip } from "antd";

import { useTheme } from "@/shared/lib/useTheme";

interface ThemeToggleProps {
  /**
   * Display style of the toggle
   */
  variant?: "icon" | "text" | "both";

  /**
   * Size of the button
   */
  size?: "small" | "middle" | "large";
}

/**
 * Toggle button for switching between light and dark themes
 * 
 * @example
 * ```tsx
 * // Icon only (default)
 * <ThemeToggle />
 * 
 * // With text
 * <ThemeToggle variant="both" />
 * ```
 */
export function ThemeToggle({ variant = "icon", size = "middle" }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme();

  const isDark = theme === "dark";
  const icon = isDark ? <SunOutlined /> : <MoonOutlined />;
  const label = isDark ? "Light Mode" : "Dark Mode";

  const button = (
    <Button
      type="text"
      size={size}
      icon={variant !== "text" ? icon : undefined}
      onClick={toggleTheme}
      aria-label={`Switch to ${isDark ? "light" : "dark"} mode`}
    >
      {variant === "text" || variant === "both" ? label : null}
    </Button>
  );

  // Only wrap in tooltip for icon-only variant
  if (variant === "icon") {
    return <Tooltip title={label}>{button}</Tooltip>;
  }

  return button;
}
