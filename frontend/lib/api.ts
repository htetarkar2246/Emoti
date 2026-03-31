const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "";
const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE_URL || "ws://localhost:8000";
const CONTROL_HMAC_SECRET = process.env.NEXT_PUBLIC_CONTROL_HMAC_SECRET || "";

function normalizeBase(base: string): string {
  const trimmed = base.trim().replace(/\/+$/, "");
  // 0.0.0.0 works for server bind, but browser should call current host.
  return trimmed.replace("0.0.0.0", window.location.hostname);
}

export function apiBase() {
  if (typeof window === "undefined") return API_BASE || "http://localhost:8000";
  if (API_BASE) return normalizeBase(API_BASE);
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

export function wsBase() {
  if (typeof window === "undefined") return WS_BASE;
  const normalized = normalizeBase(WS_BASE || "");
  if (normalized) return normalized;
  const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${wsProtocol}//${window.location.hostname}:8000`;
}

export function bearerHeaders() {
  const token = typeof window !== "undefined" ? localStorage.getItem("emoti_access") : "";
  const headers: Record<string, string> = {};
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export function controlHmacSecret() {
  return CONTROL_HMAC_SECRET;
}
