export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function humanizeValidation(first: { msg?: string; loc?: unknown[] } | undefined): string {
  if (!first) return "Please check the form and try again.";
  const msg = typeof first.msg === "string" ? first.msg : "Invalid input";
  const loc = Array.isArray(first.loc) ? first.loc : [];
  const field = String(loc[loc.length - 1] ?? "");

  if (field === "password" && msg.includes("at least 8")) {
    return "Password must be at least 8 characters.";
  }
  if (field === "username" && msg.includes("pattern")) {
    return "Username can only contain letters, numbers, dot, underscore, and hyphen.";
  }
  if ((field === "face_embedding" || field === "image_base64") && msg.includes("at least")) {
    return "Please capture face data from webcam before submitting.";
  }
  return msg;
}

type JsonRequestOptions = {
  headers?: Record<string, string>;
  timeoutMs?: number;
};

const DEFAULT_TIMEOUT_MS = 10000;

async function requestJson<TResponse>(
  url: string,
  method: "POST" | "PUT",
  payload: unknown,
  options?: JsonRequestOptions
): Promise<TResponse> {
  let res: Response;
  const controller = new AbortController();
  const timeoutMs = options?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);
  try {
    res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
  } catch (err: unknown) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Request timed out. Please try again.", 0);
    }
    throw new ApiError("Cannot reach backend API. Ensure backend is running at http://localhost:8000.", 0);
  } finally {
    globalThis.clearTimeout(timeoutId);
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    let detail = "Request failed";
    if (typeof body?.detail === "string") {
      detail = body.detail;
    } else if (Array.isArray(body?.detail)) {
      const first = body.detail[0];
      detail = humanizeValidation(first);
    } else if (res.status === 409) {
      detail = "Username already exists";
    } else {
      detail = `Request failed (${res.status})`;
    }
    throw new ApiError(detail, res.status);
  }
  return body as TResponse;
}

export async function postJson<TResponse>(url: string, payload: unknown, options?: JsonRequestOptions): Promise<TResponse> {
  return requestJson(url, "POST", payload, options);
}

export async function putJson<TResponse>(url: string, payload: unknown, options?: JsonRequestOptions): Promise<TResponse> {
  return requestJson(url, "PUT", payload, options);
}
