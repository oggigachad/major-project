// Middleware — protects /dashboard*, bounces authenticated users away from
// the auth pages, and applies security headers to every response.
// EDGE RUNTIME: imports only edge-safe code (jose) — no Prisma/bcrypt/redis.

import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';
import { ACCESS_COOKIE, REFRESH_COOKIE, verifyAccessToken } from '@/lib/jwt';
import { defaultHome, safeNext } from '@/lib/redirect';

const AUTH_PAGES = ['/login', '/signup'];

// ---- Content-Security-Policy (built once; NEXT_PUBLIC_* is inlined at build) ----
const IS_DEV = process.env.NODE_ENV !== 'production';

function originOf(url: string | undefined): string | null {
  try {
    return url ? new URL(url).origin : null;
  } catch {
    return null;
  }
}

const API_ORIGIN = originOf(process.env.NEXT_PUBLIC_API_BASE_URL);
const API_WS_ORIGIN = API_ORIGIN ? API_ORIGIN.replace(/^http/, 'ws') : null;
// Where browsers PUT presigned uploads and load uploaded images from.
const STORAGE_ORIGIN = originOf(process.env.NEXT_PUBLIC_STORAGE_ORIGIN);
const GA = Boolean(process.env.NEXT_PUBLIC_GA_ID);
const GA_SCRIPT = 'https://www.googletagmanager.com';
const GA_CONNECT = 'https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com';
const GA_IMG = 'https://*.google-analytics.com https://*.googletagmanager.com';

const join = (...parts: (string | null | false)[]) => parts.filter(Boolean).join(' ');

function generateNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

export function buildCsp(nonce: string, isDev = IS_DEV): string {
  const scriptSrc = isDev
    ? join("script-src 'self' 'unsafe-inline' 'unsafe-eval'", GA && GA_SCRIPT)
    : join("script-src 'self'", `'nonce-${nonce}'`, "'strict-dynamic'", GA && GA_SCRIPT);

  return [
    "default-src 'self'",
    scriptSrc,
    "style-src 'self' 'unsafe-inline'",
    join("img-src 'self' data: blob:", API_ORIGIN, STORAGE_ORIGIN, GA && GA_IMG),
    "font-src 'self' data:",
    join(
      "connect-src 'self'",
      API_ORIGIN,
      API_WS_ORIGIN,
      STORAGE_ORIGIN,
      GA && GA_CONNECT,
      isDev && 'http://localhost:8000 http://127.0.0.1:8000 http://localhost:9000 http://127.0.0.1:9000 ws: wss:'
    ),
    "media-src 'self' blob:",
    "frame-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ]
    .filter(Boolean)
    .join('; ');
}

function applySecurityHeaders(res: NextResponse, csp: string): NextResponse {
  res.headers.set('X-Frame-Options', 'DENY');
  res.headers.set('X-Content-Type-Options', 'nosniff');
  res.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.headers.set('X-DNS-Prefetch-Control', 'off');
  res.headers.set('Permissions-Policy', 'camera=(self), microphone=(self), geolocation=(), payment=()');
  if (!IS_DEV) {
    res.headers.set('Strict-Transport-Security', 'max-age=63072000; includeSubDomains; preload');
  }
  res.headers.set('Cross-Origin-Opener-Policy', 'same-origin');
  res.headers.set('Content-Security-Policy', csp);
  return res;
}

export async function middleware(req: NextRequest) {
  const nonce = generateNonce();
  const csp = buildCsp(nonce);
  const { pathname } = req.nextUrl;
  const token = req.cookies.get(ACCESS_COOKIE)?.value;
  const payload = token ? await verifyAccessToken(token) : null;
  // An expired access token is fine as long as a refresh cookie exists —
  // the dashboard's silent refresh will mint a fresh one on mount.
  const hasRefresh = Boolean(req.cookies.get(REFRESH_COOKIE)?.value);

  // Protect dashboard, candidate portal, assessment rooms, and interview rooms
  const isProtectedPath =
    pathname.startsWith('/dashboard') ||
    pathname.startsWith('/portal') ||
    pathname.startsWith('/assessment') ||
    pathname.startsWith('/interview');

  if (isProtectedPath && !payload && !hasRefresh) {
    const loginUrl = new URL('/login', req.url);
    loginUrl.searchParams.set('next', pathname + req.nextUrl.search);
    const res = NextResponse.redirect(loginUrl);
    res.cookies.delete(ACCESS_COOKIE);
    return applySecurityHeaders(res, csp);
  }

  // Staff and candidates each have their own area.
  if (payload) {
    const isCandidate = payload.role === 'CANDIDATE';
    if (isCandidate && pathname.startsWith('/dashboard')) {
      return applySecurityHeaders(NextResponse.redirect(new URL('/portal', req.url)), csp);
    }
    if (!isCandidate && pathname.startsWith('/portal')) {
      return applySecurityHeaders(NextResponse.redirect(new URL('/dashboard', req.url)), csp);
    }
  }

  // Signed-in users shouldn't sit on login/signup. A link they opened while
  // signed out (`?next=`) is honoured so it lands on the room it was meant for.
  if (AUTH_PAGES.includes(pathname) && payload) {
    const dest = safeNext(req.nextUrl.searchParams.get('next')) ?? defaultHome(payload.role);
    return applySecurityHeaders(NextResponse.redirect(new URL(dest, req.url)), csp);
  }

  const requestHeaders = new Headers(req.headers);
  requestHeaders.set('x-nonce', nonce);
  requestHeaders.set('Content-Security-Policy', csp);

  return applySecurityHeaders(NextResponse.next({ request: { headers: requestHeaders } }), csp);
}

export const config = {
  matcher: [
    // Everything except Next internals and public static assets.
    '/((?!_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|ico|webp|woff2?)$).*)',
  ],
};
