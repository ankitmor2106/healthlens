import type { ApiErrorBody } from "./types";
import { hardNavigate } from "../navigation";

/** Base path of the backend API. Always same-origin; next.config.ts proxies it to API_URL. */
export const API_BASE = "/api/v1";
export const CSRF_COOKIE = "hl_csrf";
export const CSRF_HEADER = "X-CSRF-Token";

/** 401 error codes that mean "your access token is missing/expired — try a refresh". */
export const REFRESHABLE_CODES = new Set(["token_expired", "not_authenticated", "invalid_token"]);

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
/** Auth endpoints never trigger the refresh-and-retry logic (they *are* the auth flow). */
const NO_REFRESH_PATHS = [
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/logout",
  "/auth/forgot-password",
  "/auth/reset-password",
  "/auth/verify-email",
  "/auth/resend-verification",
  "/auth/session",
];

export interface FieldError {
  field: string;
  message: string;
}

/** A user-safe API error. `message` comes from the backend and is already safe to display. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly correlationId: string | null;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>, correlationId?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details ?? {};
    this.correlationId = correlationId ?? null;
  }

  /** Field-level validation errors (`details.fields`). */
  get fields(): FieldError[] {
    const f = this.details.fields;
    return Array.isArray(f) ? (f.filter((x) => x && typeof x === "object") as FieldError[]) : [];
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

/** Reads a (non-httpOnly) cookie. Only `hl_csrf` and `NEXT_LOCALE` are readable by design. */
export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const c = part.trim();
    if (c.startsWith(prefix)) return decodeURIComponent(c.slice(prefix.length));
  }
  return null;
}

export async function parseErrorResponse(res: Response): Promise<ApiError> {
  let body: Partial<ApiErrorBody> | null = null;
  try {
    body = (await res.json()) as Partial<ApiErrorBody>;
  } catch {
    body = null;
  }
  const err = body?.error;
  if (err && typeof err.code === "string") {
    return new ApiError(res.status, err.code, err.message || "Request failed.", err.details, err.correlation_id);
  }
  const fallback =
    res.status === 413
      ? { code: "file_too_large", message: "The file is too large." }
      : res.status >= 500
        ? { code: "server_unavailable", message: "The service is temporarily unavailable. Please try again." }
        : { code: "http_error", message: "Request failed." };
  return new ApiError(res.status, fallback.code, fallback.message);
}

// ---- session expiry handling ------------------------------------------------------------
type AuthFailureHandler = (nextPath: string) => void;

const defaultAuthFailure: AuthFailureHandler = (nextPath) => {
  if (typeof window === "undefined") return;
  if (window.location.pathname.startsWith("/login")) return;
  hardNavigate(`/login?next=${encodeURIComponent(nextPath)}`);
};

let authFailureHandler: AuthFailureHandler = defaultAuthFailure;

/** Override what happens when the session cannot be refreshed (used by tests). */
export function setAuthFailureHandler(handler: AuthFailureHandler | null): void {
  authFailureHandler = handler ?? defaultAuthFailure;
}

function currentPath(): string {
  if (typeof window === "undefined") return "/dashboard";
  return `${window.location.pathname}${window.location.search}`;
}

let refreshInFlight: Promise<boolean> | null = null;

/**
 * Exchanges the httpOnly refresh cookie for a new session. Concurrent callers share one
 * request so a burst of 401s results in a single refresh.
 */
export function refreshSession(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  const attempt = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: csrfHeaders("POST"),
      });
      return res.ok;
    } catch {
      return false;
    }
  })();
  refreshInFlight = attempt;
  // Callers already hold this promise; later 401s start a fresh refresh.
  void attempt.finally(() => {
    if (refreshInFlight === attempt) refreshInFlight = null;
  });
  return attempt;
}

function csrfHeaders(method: string): Record<string, string> {
  if (SAFE_METHODS.has(method.toUpperCase())) return {};
  const token = readCookie(CSRF_COOKIE);
  return token ? { [CSRF_HEADER]: token } : {};
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  /** JSON body (serialised automatically). */
  json?: unknown;
  /** Raw body (FormData etc.). */
  body?: BodyInit;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
  /** When false, a failed refresh does not redirect to /login (e.g. optional session checks). */
  redirectOnAuthFailure?: boolean;
  /** Return the raw Response (for file downloads). */
  raw?: boolean;
}

export function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    params.set(k, String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

function shouldTryRefresh(path: string): boolean {
  return !NO_REFRESH_PATHS.some((p) => path.startsWith(p));
}

/**
 * The backend always answers with JSON (even for unhandled errors). A 5xx without a JSON body
 * therefore comes from the Next.js rewrite proxy itself — typically a pooled keep-alive socket
 * that the API server closed at the same moment (ECONNRESET) — so the request never reached
 * the API and is safe to send once more.
 */
export function isProxyFailure(res: Response): boolean {
  return res.status >= 500 && !(res.headers.get("content-type") ?? "").includes("application/json");
}

async function send(path: string, opts: RequestOptions): Promise<Response> {
  const res = await sendOnce(path, opts);
  if (!isProxyFailure(res)) return res;
  await new Promise((r) => setTimeout(r, 150));
  return sendOnce(path, opts);
}

async function sendOnce(path: string, opts: RequestOptions): Promise<Response> {
  const method = opts.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json", ...csrfHeaders(method) };
  let body: BodyInit | undefined = opts.body;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  return fetch(buildUrl(path, opts.query), {
    method,
    headers,
    body,
    credentials: "include",
    signal: opts.signal,
    cache: "no-store",
  });
}

/**
 * Core request helper: same-origin, cookies included, CSRF header on every non-GET request,
 * one transparent refresh-and-retry on expired sessions, then redirect to /login.
 */
export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  let res: Response;
  try {
    res = await send(path, opts);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "network_error", "Could not reach the server. Check your connection and try again.");
  }

  if (res.status === 401 && shouldTryRefresh(path)) {
    const err = await parseErrorResponse(res.clone());
    if (REFRESHABLE_CODES.has(err.code)) {
      const refreshed = await refreshSession();
      if (refreshed) {
        res = await send(path, opts);
      } else {
        if (opts.redirectOnAuthFailure !== false) authFailureHandler(currentPath());
        throw err;
      }
      if (res.status === 401) {
        const again = await parseErrorResponse(res);
        if (opts.redirectOnAuthFailure !== false) authFailureHandler(currentPath());
        throw again;
      }
    }
  }

  if (!res.ok) throw await parseErrorResponse(res);
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/** Downloads a file through the authenticated API and saves it with the server-suggested name. */
export async function downloadFile(path: string, query: RequestOptions["query"], fallbackName: string): Promise<void> {
  const res = await apiRequest<Response>(path, { query, raw: true });
  const blob = await res.blob();
  const disposition = res.headers.get("content-disposition") ?? "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const name = match?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
