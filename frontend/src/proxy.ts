import { NextResponse, type NextRequest } from "next/server";

/**
 * Optimistic route protection only: redirects to /login when no session cookie is present.
 * Real enforcement is the backend (every API call is authenticated).
 *
 * `hl_refresh` is scoped to /api/v1/auth, so page requests never carry it; the readable
 * `hl_csrf` cookie (same lifetime as the refresh token) signals that a refreshable session
 * may still exist after the short-lived `hl_access` cookie has expired.
 */
const SESSION_COOKIES = ["hl_access", "hl_refresh", "hl_csrf"];

export function proxy(request: NextRequest) {
  const hasSession = SESSION_COOKIES.some((name) => request.cookies.has(name));
  if (hasSession) return NextResponse.next();
  const url = request.nextUrl.clone();
  const next = `${request.nextUrl.pathname}${request.nextUrl.search}`;
  url.pathname = "/login";
  url.search = `?next=${encodeURIComponent(next)}`;
  return NextResponse.redirect(url);
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/upload/:path*",
    "/reports/:path*",
    "/trends/:path*",
    "/find-care/:path*",
    "/profile/:path*",
    "/settings/:path*",
    "/admin/:path*",
  ],
};
