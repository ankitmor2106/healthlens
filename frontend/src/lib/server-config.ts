import type { PublicConfig } from "./api/types";

const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

/** Server-side read of the public config for static pages; falls back to safe defaults. */
export async function getPublicConfigServer(): Promise<Pick<PublicConfig, "max_upload_bytes" | "max_pdf_pages" | "emergency_number">> {
  const fallback = { max_upload_bytes: 10 * 1024 * 1024, max_pdf_pages: 20, emergency_number: "112" };
  try {
    const res = await fetch(`${API_URL}/api/v1/config/public`, { next: { revalidate: 300 }, signal: AbortSignal.timeout(3000) });
    if (!res.ok) return fallback;
    const data = (await res.json()) as PublicConfig;
    return { max_upload_bytes: data.max_upload_bytes, max_pdf_pages: data.max_pdf_pages, emergency_number: data.emergency_number };
  } catch {
    return fallback;
  }
}
