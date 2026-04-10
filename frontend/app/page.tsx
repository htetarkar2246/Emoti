"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import ThemeSwitcher from "@/components/theme/ThemeSwitcher";
import { useTheme } from "@/components/theme/useTheme";
import { fetchMe, logoutToLogin } from "@/lib/authClient";
import { buildThemeConfig, fetchDashboardThemeConfig, saveDashboardThemeConfig } from "@/lib/themePreference";
import { ThemeName } from "@/lib/theme";

export default function HomePage() {
  const { theme, setGuestTheme, setUserTheme, resetToGuestTheme } = useTheme();
  const [loggedIn, setLoggedIn] = useState(false);
  const [themeSaving, setThemeSaving] = useState(false);
  const [themeConfig, setThemeConfig] = useState<ReturnType<typeof buildThemeConfig> | null>(null);

  useEffect(() => {
    fetchMe()
      .then(async (me) => {
        const isLoggedIn = Boolean(me);
        setLoggedIn(isLoggedIn);
        if (!isLoggedIn) return;
        const cfg = await fetchDashboardThemeConfig();
        if (!cfg) return;
        setThemeConfig(cfg);
        setUserTheme(cfg.theme as ThemeName);
      })
      .catch(() => setLoggedIn(false));
  }, [setUserTheme]);

  function handleLogout() {
    resetToGuestTheme();
    logoutToLogin();
    setLoggedIn(false);
  }

  async function handleThemeChange(nextTheme: ThemeName) {
    if (nextTheme === theme || themeSaving) return;
    const previousTheme = theme;
    const nextConfig = buildThemeConfig(themeConfig, nextTheme);
    if (loggedIn) {
      setUserTheme(nextTheme);
    } else {
      setGuestTheme(nextTheme);
    }
    setThemeSaving(true);
    try {
      if (loggedIn) {
        const saved = await saveDashboardThemeConfig(nextConfig);
        setThemeConfig(saved);
      } else {
        setThemeConfig(nextConfig);
      }
    } catch {
      if (loggedIn) {
        setUserTheme(previousTheme);
      } else {
        setGuestTheme(previousTheme);
      }
    } finally {
      setThemeSaving(false);
    }
  }

  return (
    <main className="shell">
      <section className="panel page-section">
        <div className="panel-header">
          <h1>Emoti AIoT Dashboard</h1>
          <ThemeSwitcher theme={theme} onChange={handleThemeChange} disabled={themeSaving} />
        </div>
        <p className="lead">Face-gated robot control with encrypted wireless links, emotion-reactive OLED eyes, and MacBook built-in camera support.</p>
        <div className="actions-row" style={{ marginTop: "0.75rem" }}>
          {loggedIn ? (
            <>
              <Link className="btn btn-primary" href="/dashboard">
                Go to Dashboard
              </Link>
              <button className="btn btn-warn" onClick={handleLogout}>
                Logout
              </button>
            </>
          ) : (
            <>
              <Link className="btn btn-primary" href="/login">
                Login
              </Link>
              <Link className="btn btn-warn" href="/register">
                Register
              </Link>
            </>
          )}
        </div>
      </section>
    </main>
  );
}
