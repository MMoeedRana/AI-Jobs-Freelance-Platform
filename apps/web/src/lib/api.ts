/**
 * Typed client for the FastAPI backend (same-origin via the /api/v1 rewrite).
 * - Sends the CSRF double-submit header on unsafe methods (fetching the cookie first if needed).
 * - On 401, transparently rotates the refresh token once and retries.
 * - Normalises the backend error envelope into ApiError.
 */

export type AccountType = "talent" | "employer";

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  kind: string;
  role: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  account_type: AccountType;
  platform_role: string;
  email_verified: boolean;
  created_at: string;
  organizations: OrganizationSummary[];
}

export interface SessionInfo {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_used_at: string;
  current: boolean;
}

export interface ComponentHealth {
  status: "ok" | "degraded" | "down" | "not_configured";
  latency_ms: number | null;
  detail: string | null;
}

export interface Health {
  status: "ok" | "degraded" | "down";
  version: string;
  environment: string;
  components: Record<string, ComponentHealth>;
}

export interface ProviderStatus {
  name: string;
  priority: number;
  model: string;
  embedding_model: string | null;
  configured: boolean;
  circuit_open: boolean;
  supports_embeddings: boolean;
}

export interface AssistResponse {
  result: { headline: string; tips: string[]; caution: string | null };
  provider: string;
  model: string;
  latency_ms: number;
  disclaimer: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code: string,
    public details?: unknown,
    public requestId?: string | null,
  ) {
    super(message);
  }
  fieldErrors(): Record<string, string> {
    if (!Array.isArray(this.details)) return {};
    return Object.fromEntries(
      (this.details as { field?: string; message?: string }[])
        .filter((d) => d.field && d.message)
        .map((d) => [d.field!, d.message!.replace(/^Value error, /, "")]),
    );
  }
}

const BASE = "/api/v1";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const NO_REFRESH = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/csrf"];

function readCookie(name: string) {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]!) : null;
}

let csrfPromise: Promise<string> | null = null;
async function csrfToken(): Promise<string> {
  const existing = readCookie("nv_csrf");
  if (existing) return existing;
  csrfPromise ??= fetch(`${BASE}/auth/csrf`, { credentials: "same-origin" })
    .then(() => readCookie("nv_csrf") ?? "")
    .finally(() => (csrfPromise = null));
  return csrfPromise;
}

let refreshPromise: Promise<boolean> | null = null;
function refreshSession(): Promise<boolean> {
  refreshPromise ??= (async () => {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": await csrfToken() },
    });
    return res.ok;
  })().finally(() => (refreshPromise = null));
  return refreshPromise;
}

export async function api<T>(
  path: string,
  { method = "GET", body, signal }: { method?: string; body?: unknown; signal?: AbortSignal } = {},
  retried = false,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (UNSAFE.has(method)) headers["X-CSRF-Token"] = await csrfToken();

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("We couldn't reach the server. Check your connection and try again.", 0, "network_error");
  }

  if (res.status === 401 && !retried && !NO_REFRESH.some((p) => path.startsWith(p))) {
    if (await refreshSession()) return api<T>(path, { method, body, signal }, true);
  }
  if (res.status === 403 && !retried) {
    // CSRF cookie may have expired: refresh it once and retry.
    const peek = await res.clone().json().catch(() => null);
    if (peek?.error?.code === "csrf_failed") {
      document.cookie = "nv_csrf=; Max-Age=0; path=/";
      return api<T>(path, { method, body, signal }, true);
    }
  }

  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error;
    throw new ApiError(
      e?.message ?? (res.status >= 500 ? "The service is temporarily unavailable." : "Request failed."),
      res.status,
      e?.code ?? "http_error",
      e?.details,
      e?.request_id,
    );
  }
  return data as T;
}

export const authApi = {
  me: () => api<User>("/auth/me"),
  login: (email: string, password: string) => api<User>("/auth/login", { method: "POST", body: { email, password } }),
  register: (body: {
    full_name: string;
    email: string;
    password: string;
    account_type: AccountType;
    organization_name?: string;
    accept_terms: boolean;
    ai_processing_consent: boolean;
    marketing_consent: boolean;
  }) => api<User>("/auth/register", { method: "POST", body }),
  logout: () => api<{ message: string }>("/auth/logout", { method: "POST" }),
  forgot: (email: string) => api<{ message: string }>("/auth/forgot-password", { method: "POST", body: { email } }),
  reset: (token: string, password: string) =>
    api<{ message: string }>("/auth/reset-password", { method: "POST", body: { token, password } }),
  verify: (token: string) => api<{ message: string }>("/auth/verify-email", { method: "POST", body: { token } }),
  resendVerification: () => api<{ message: string }>("/auth/resend-verification", { method: "POST" }),
  sessions: () => api<SessionInfo[]>("/auth/sessions"),
  revokeSession: (id: string) => api<{ message: string }>(`/auth/sessions/${id}`, { method: "DELETE" }),
};

export const systemApi = {
  ready: () => api<Health>("/health/ready"),
  providers: () => api<ProviderStatus[]>("/ai/providers"),
  assist: (prompt: string) => api<AssistResponse>("/ai/assist", { method: "POST", body: { prompt } }),
};
