import { apiBase, bearerHeaders } from "@/lib/api";
import { postJson } from "@/lib/http";

export type MeResponse = {
  username: string;
  is_admin: boolean;
};

export function getAccessToken(): string {
  return typeof window !== "undefined" ? localStorage.getItem("emoti_access") || "" : "";
}

export function clearAuthTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("emoti_access");
  localStorage.removeItem("emoti_refresh");
  sessionStorage.removeItem("emoti_access");
  sessionStorage.removeItem("emoti_refresh");
}

export function logoutToLogin(): void {
  clearAuthTokens();
  if (typeof window !== "undefined") {
    window.location.replace("/login");
  }
}

export async function refreshAccessToken(): Promise<boolean> {
  if (typeof window === "undefined") return false;
  const refreshToken = localStorage.getItem("emoti_refresh") || "";
  if (!refreshToken) return false;
  try {
    const data = await postJson<{ access_token: string; refresh_token: string }>(`${apiBase()}/auth/refresh`, {
      refresh_token: refreshToken,
    });
    localStorage.setItem("emoti_access", data.access_token);
    localStorage.setItem("emoti_refresh", data.refresh_token);
    return true;
  } catch {
    clearAuthTokens();
    return false;
  }
}

export async function fetchMe(): Promise<MeResponse | null> {
  if (typeof window !== "undefined") {
    const hasAccess = Boolean(localStorage.getItem("emoti_access"));
    const hasRefresh = Boolean(localStorage.getItem("emoti_refresh"));
    if (!hasAccess && !hasRefresh) return null;
  }
  let res = await fetch(`${apiBase()}/auth/me`, { headers: bearerHeaders() });
  if (res.status === 401) {
    const refreshed = await refreshAccessToken();
    if (!refreshed) return null;
    res = await fetch(`${apiBase()}/auth/me`, { headers: bearerHeaders() });
  }
  if (!res.ok) return null;
  return (await res.json()) as MeResponse;
}

type AuthenticatedFetchInit = RequestInit & {
  retryOnUnauthorized?: boolean;
};

export async function authenticatedFetch(input: string, init?: AuthenticatedFetchInit): Promise<Response> {
  let res = await fetch(input, {
    ...init,
    headers: { ...(init?.headers || {}), ...bearerHeaders() },
  });

  if (res.status === 401 && init?.retryOnUnauthorized !== false) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      res = await fetch(input, {
        ...init,
        headers: { ...(init?.headers || {}), ...bearerHeaders() },
      });
    }
  }

  return res;
}
