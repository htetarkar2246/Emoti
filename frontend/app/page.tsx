"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import ThemeSwitcher from "@/components/theme/ThemeSwitcher";
import { useTheme } from "@/components/theme/useTheme";
import { fetchMe, logoutToLogin } from "@/lib/authClient";
import { buildThemeConfig, fetchDashboardThemeConfig, saveDashboardThemeConfig } from "@/lib/themePreference";
import { ThemeName } from "@/lib/theme";

export default function HomePage() {
  const { theme, setTheme } = useTheme();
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
        setTheme(cfg.theme as ThemeName);
      })
      .catch(() => setLoggedIn(false));
  }, [setTheme]);

  function handleLogout() {
    logoutToLogin();
    setLoggedIn(false);
  }

  async function handleThemeChange(nextTheme: ThemeName) {
    if (nextTheme === theme || themeSaving) return;
    const previousTheme = theme;
    const nextConfig = buildThemeConfig(themeConfig, nextTheme);
    setTheme(nextTheme);
    setThemeSaving(true);
    try {
      if (loggedIn) {
        const saved = await saveDashboardThemeConfig(nextConfig);
        setThemeConfig(saved);
      } else {
        setThemeConfig(nextConfig);
      }
    } catch {
      setTheme(previousTheme);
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
        <p className="lead">Face-gated robot control with encrypted wireless links and emotion-reactive OLED eyes.</p>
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
