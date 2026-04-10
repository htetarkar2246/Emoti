export const GUEST_THEME_STORAGE_KEY = "emoti_guest_theme";
export const LEGACY_THEME_STORAGE_KEY = "emoti_theme";

export type ThemeName = "mission" | "space" | "amber" | "forest" | "mono";

export const DEFAULT_THEME: ThemeName = "mission";

export function isThemeName(value: unknown): value is ThemeName {
  return value === "mission" || value === "space" || value === "amber" || value === "forest" || value === "mono";
}

export function normalizeTheme(value: unknown): ThemeName {
  if (value === "ice") return "space";
  return isThemeName(value) ? value : DEFAULT_THEME;
}
