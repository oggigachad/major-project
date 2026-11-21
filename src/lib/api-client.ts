"use client";

/* ------------------------------------------------------------------ */
/* Env-driven API client — zero hard-coded endpoints or URLs.          */
/*                                                                     */
/* Resolution order for the API base:                                  */
/*   1. NEXT_PUBLIC_API_BASE_URL  — direct mode (e.g. http://localhost:8000)      */
/*   2. NEXT_PUBLIC_API_PORT     — gateway proxy mode: same-origin path +          */
/*                                 ?XTransformPort=<port> (sandbox preview)        */
/*   3. neither                   — same-origin relative (reverse proxy) */
/* ------------------------------------------------------------------ */

const BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/+$/, "");
const GATEWAY_PORT = (process.env.NEXT_PUBLIC_API_PORT ?? "").trim();

export function apiUrl(path: string): string {
  if (BASE_URL) return `${BASE_URL}${path}`;
  if (GATEWAY_PORT) {
    return `${path}${path.includes("?") ? "&" : "?"}XTransformPort=${encodeURIComponent(GATEWAY_PORT)}`;
  }
  return path;
}

export function wsUrl(path: string): string {
  if (typeof window === "undefined") return "";
  if (BASE_URL) {
    try {
      const url = new URL(BASE_URL);
      const proto = url.protocol === "https:" ? "wss:" : "ws:";
      return `${proto}//${url.host}${path}`;
    } catch {
      const proto = BASE_URL.startsWith("https") ? "wss:" : "ws:";
      const host = BASE_URL.replace(/^https?:\/\//, "");
      return `${proto}//${host}${path}`;
    }
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host = window.location.host;
  let full = `${proto}//${host}${path}`;
  if (GATEWAY_PORT) {
    full += `${full.includes("?") ? "&" : "?"}XTransformPort=${encodeURIComponent(GATEWAY_PORT)}`;
  }
  return full;
}

const AUTH_PREFIX = "/api/v1/auth/";

/**
 * Renew the session. Every caller that finds an expired access token ends up
 * here at the same moment (a dashboard fires many requests in parallel), so
 * the calls are collapsed into one in-flight request. Without this the second
 * request would present an already-rotated refresh token and be treated as a
 * replay, signing the user out.
 */
let refreshInFlight: Promise<boolean> | null = null;

export function refreshSession(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(apiUrl("/api/v1/auth/refresh"), { method: "POST", credentials: "include" })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        // Keep the settled result briefly so late arrivals reuse it.
        setTimeout(() => {
          refreshInFlight = null;
        }, 1500);
      });
  }
  return refreshInFlight;
}

/**
 * fetch wrapper with cookies + one silent access-token refresh.
 * If a request comes back 401 (access token expired), we renew the session
 * once (shared across concurrent requests) and replay the original request.
 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const send = () =>
    fetch(apiUrl(path), {
      ...init,
      credentials: "include",
      headers: { ...(init.headers ?? {}) },
    });

  let res = await send();
  if (res.status === 401 && !path.startsWith(AUTH_PREFIX)) {
    if (await refreshSession()) res = await send();
  }
  return res;
}

export interface ApiProblem {
  message: string;
  code?: string;
  emailHint?: string;
  status: number;
}

/** Read the standard error envelope, including the machine-readable code. */
export async function apiProblem(res: Response, fallback = "Request failed"): Promise<ApiProblem> {
  try {
    const data = await res.json();
    return {
      message: data.error ?? fallback,
      code: data.code ?? data.extra?.code,
      emailHint: data.email_hint ?? data.extra?.email_hint,
      status: res.status,
    };
  } catch {
    return { message: fallback, status: res.status };
  }
}

/** Extract the standard error message from an API response. */
export async function apiError(res: Response, fallback = "Request failed"): Promise<string> {
  return (await apiProblem(res, fallback)).message;
}
