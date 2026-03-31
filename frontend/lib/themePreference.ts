import { apiBase, bearerHeaders } from "@/lib/api";
import { putJson } from "@/lib/http";
import { refreshAccessToken } from "@/lib/authClient";
import { DEFAULT_THEME, normalizeTheme, ThemeName } from "@/lib/theme";

export type DashboardThemeConfig = {
  layout: Record<string, unknown>;
  theme: string;
  widgets: Record<string, boolean>;
};

export const DEFAULT_THEME_CONFIG: DashboardThemeConfig = {
  layout: {},
  theme: DEFAULT_THEME,
  widgets: { stream: true, telemetry: true, emotion: true, security: true },
};

export async function fetchDashboardThemeConfig(): Promise<DashboardThemeConfig | null> {
  let res = await fetch(`${apiBase()}/dashboard/config`, { headers: bearerHeaders() });
  if (res.status === 401) {
    const refreshed = await refreshAccessToken();
    if (!refreshed) return null;
    res = await fetch(`${apiBase()}/dashboard/config`, { headers: bearerHeaders() });
  }
  if (!res.ok) return null;

  const cfg = (await res.json()) as Partial<DashboardThemeConfig>;
  return {
    layout: cfg.layout || {},
    theme: normalizeTheme(cfg.theme),
    widgets: (cfg.widgets as Record<string, boolean> | undefined) || DEFAULT_THEME_CONFIG.widgets,
  };
}

export async function saveDashboardThemeConfig(config: DashboardThemeConfig): Promise<DashboardThemeConfig> {
  return putJson<DashboardThemeConfig>(`${apiBase()}/dashboard/config`, config, { headers: bearerHeaders() });
}

export function buildThemeConfig(base: DashboardThemeConfig | null, theme: ThemeName): DashboardThemeConfig {
  return {
    layout: base?.layout || {},
    widgets: base?.widgets || DEFAULT_THEME_CONFIG.widgets,
    theme,
  };
}
