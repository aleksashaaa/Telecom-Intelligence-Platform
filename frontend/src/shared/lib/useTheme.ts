/**
 * Theme Hook
 *
 * Provides synchronized theme state across all components using useSyncExternalStore:
 * - Get current theme
 * - Toggle between light/dark
 * - Set specific theme
 * - Persist preference in localStorage and sync data-theme attribute
 */

import { useEffect, useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

const THEME_STORAGE_KEY = "telecom-intelligence-theme";
const THEME_ATTRIBUTE = "data-theme";

function readInitialTheme(): Theme {
  const stored = localStorage.getItem(THEME_STORAGE_KEY);
  if (stored === "light" || stored === "dark") {
    return stored;
  }
  if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return "dark";
  }
  return "light";
}

let currentTheme: Theme = readInitialTheme();
const listeners = new Set<() => void>();

function applyThemeToDocument(theme: Theme, persist: boolean): void {
  document.documentElement.setAttribute(THEME_ATTRIBUTE, theme);
  if (persist) {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  }
}

function setThemeInternal(nextTheme: Theme, persist: boolean): void {
  currentTheme = nextTheme;
  applyThemeToDocument(nextTheme, persist);
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSnapshot(): Theme {
  return currentTheme;
}

// Apply initial theme immediately on module load
applyThemeToDocument(currentTheme, false);

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);

  useEffect(() => {
    applyThemeToDocument(theme, false);

    const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    const handleChange = (e: MediaQueryListEvent) => {
      if (!localStorage.getItem(THEME_STORAGE_KEY)) {
        setThemeInternal(e.matches ? "dark" : "light", false);
      }
    };

    mediaQuery.addEventListener("change", handleChange);
    return () => mediaQuery.removeEventListener("change", handleChange);
  }, [theme]);

  const toggleTheme = () => {
    setThemeInternal(theme === "light" ? "dark" : "light", true);
  };

  const setThemeMode = (newTheme: Theme) => {
    setThemeInternal(newTheme, true);
  };

  return {
    theme,
    isDark: theme === "dark",
    toggleTheme,
    setTheme: setThemeMode,
  };
}
