"use client";

import { createContext, useContext, useLayoutEffect, useMemo, useState } from "react";
import { DEFAULT_THEME, GUEST_THEME_STORAGE_KEY, LEGACY_THEME_STORAGE_KEY, normalizeTheme, ThemeName } from "@/lib/theme";

type ThemeContextValue = {
  theme: ThemeName;
  setGuestTheme: (theme: ThemeName) => void;
  setUserTheme: (theme: ThemeName) => void;
  resetToGuestTheme: () => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

function applyTheme(theme: ThemeName) {
  document.documentElement.setAttribute("data-theme", theme);
}

export default function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<ThemeName>(DEFAULT_THEME);
  const [guestTheme, setGuestThemeState] = useState<ThemeName>(DEFAULT_THEME);

  useLayoutEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useLayoutEffect(() => {
    try {
      const saved = normalizeTheme(localStorage.getItem(GUEST_THEME_STORAGE_KEY) || localStorage.getItem(LEGACY_THEME_STORAGE_KEY));
      setGuestThemeState(saved);
      setThemeState(saved);
      localStorage.setItem(GUEST_THEME_STORAGE_KEY, saved);
    } catch {
      setGuestThemeState(DEFAULT_THEME);
      setThemeState(DEFAULT_THEME);
    }
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      setGuestTheme: (next) => {
        setGuestThemeState(next);
        setThemeState(next);
        try {
          localStorage.setItem(GUEST_THEME_STORAGE_KEY, next);
        } catch {
          // Ignore storage failures in restricted browser contexts.
        }
      },
      setUserTheme: (next) => {
        setThemeState(next);
      },
      resetToGuestTheme: () => {
        setThemeState(guestTheme);
      },
    }),
    [guestTheme, theme]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useThemeContext() {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error("useThemeContext must be used inside ThemeProvider");
  }
  return context;
}
