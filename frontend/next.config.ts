import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

/**
 * Server-only: where the FastAPI backend lives. The browser never talks to it directly;
 * every request goes to same-origin `/api/v1/*` and is proxied by these rewrites, so the
 * backend's httpOnly session cookies stay first-party.
 *
 * NOTE: rewrites are resolved when the server starts in `next dev`, but are compiled into the
 * build output for `next build` / standalone. Set API_URL at build time for production images.
 */
const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  // Camera is used only via the native file input (capture); geolocation only on /find-care after an explanation.
  { key: "Permissions-Policy", value: "camera=(self), geolocation=(self), microphone=(), payment=(), usb=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
];

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  experimental: {
    // Uploads (max 10 MB + multipart overhead) pass through the Next server to the API.
    proxyClientMaxBodySize: "12mb",
  },
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: `${API_URL}/api/v1/:path*` },
      { source: "/dev/:path*", destination: `${API_URL}/dev/:path*` },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

export default withNextIntl(nextConfig);
