import createClient from "openapi-fetch";
import type { paths } from "./schema";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

const CSRF_COOKIE = "hrpay_csrf";
const AUTH_PATHS_NO_REFRESH = [
  "/api/auth/login",
  "/api/auth/signup",
  "/api/auth/refresh",
  "/api/auth/logout",
  "/api/auth/accept-invite",
  "/api/auth/password-reset",
  "/api/platform", // separate, non-refreshable session
];

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const hit = document.cookie.split("; ").find((c) => c.startsWith(`${CSRF_COOKIE}=`));
  return hit ? decodeURIComponent(hit.split("=")[1]) : "";
}

function withCsrf(req: Request): Request {
  if (!["GET", "HEAD", "OPTIONS"].includes(req.method)) {
    const token = csrfToken();
    if (token) req.headers.set("X-CSRF-Token", token);
  }
  return req;
}

let refreshing: Promise<boolean> | null = null;
function refreshOnce(): Promise<boolean> {
  refreshing ??= fetch("/api/auth/refresh", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken() },
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

/** Adds the CSRF header and transparently refreshes an expired access token once. */
async function apiFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  let res = await fetch(withCsrf(input));
  const path = new URL(input.url).pathname;
  if (res.status === 401 && !AUTH_PATHS_NO_REFRESH.some((p) => path.startsWith(p))) {
    if (await refreshOnce()) res = await fetch(withCsrf(retry));
  }
  return res;
}

export const api = createClient<paths>({
  baseUrl: typeof window !== "undefined" ? window.location.origin : "http://localhost:3000",
  credentials: "include",
  fetch: apiFetch,
});

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Unwraps an openapi-fetch result, throwing a typed ApiError built from the API error envelope. */
export async function unwrap<T>(promise: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok) {
    const e = (error as { error?: { code?: string; message?: string; details?: unknown } } | undefined)?.error;
    throw new ApiError(response.status, e?.code ?? "http_error", e?.message ?? response.statusText, e?.details);
  }
  return data as T;
}

const BASE = () => (typeof window !== "undefined" ? window.location.origin : "http://localhost:3000");

/** Escape hatch for endpoints that are generic (catalogs) or non-JSON (file upload). Same auth/CSRF/refresh behaviour. */
export async function rawFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await apiFetch(new Request(new URL(path, BASE()).toString(), { credentials: "include", ...init }));
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string; details?: unknown } } | null;
    throw new ApiError(res.status, body?.error?.code ?? "http_error", body?.error?.message ?? res.statusText, body?.error?.details);
  }
  return res;
}

export async function rawJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = { ...(init.body ? { "Content-Type": "application/json" } : {}), ...(init.headers as Record<string, string> | undefined) };
  const res = await rawFetch(path, { ...init, headers });
  return (res.status === 204 ? undefined : await res.json()) as T;
}
