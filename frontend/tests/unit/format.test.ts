import { describe, expect, it } from "vitest";
import { parseAuthFragment } from "@/app/(auth)/auth/callback/auth-callback";
import { keepPreviousView } from "@/app/(app)/reports/[id]/analysis-view";
import { formatBytes, safeNextPath } from "@/lib/format";
import { googleMapsSearchUrl } from "@/lib/geolocation";

describe("safeNextPath", () => {
  it.each([
    [null, "/dashboard"],
    ["/reports/1", "/reports/1"],
    ["https://evil.example", "/dashboard"],
    ["//evil.example", "/dashboard"],
    ["/\\evil", "/dashboard"],
    ["/login?next=/x", "/dashboard"],
  ])("%s → %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("formatBytes", () => {
  it("formats sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10 MB");
  });
});

describe("parseAuthFragment", () => {
  it("reads Supabase tokens from the URL fragment", () => {
    expect(parseAuthFragment("#access_token=a.b.c&refresh_token=r1&expires_in=1800&type=recovery")).toEqual({
      access_token: "a.b.c",
      refresh_token: "r1",
      expires_in: 1800,
      type: "recovery",
      error: null,
    });
    expect(parseAuthFragment("#error=access_denied&error_description=Link+expired").error).toBe("Link expired");
  });
});

describe("googleMapsSearchUrl", () => {
  it("uses only the text the user typed", () => {
    expect(googleMapsSearchUrl(" 411001 ", (p) => `hospital near ${p}`)).toBe(
      "https://www.google.com/maps/search/?api=1&query=hospital%20near%20411001",
    );
  });
});

describe("keepPreviousView", () => {
  it("keeps the previous explanation while a symptom-check re-analysis is preliminary", () => {
    const prev = { report_id: "r", status: "completed", view: { summary: 1 }, education: { e: 1 } };
    const next = { report_id: "r", status: "preliminary", view: null, education: null, safety: { urgency: "potential_emergency" } };
    expect(keepPreviousView(prev, next)).toMatchObject({ view: { summary: 1 }, education: { e: 1 }, staleView: true, safety: { urgency: "potential_emergency" } });
    const done = { report_id: "r", status: "completed", view: { summary: 2 }, education: null };
    expect(keepPreviousView(prev, done)).toMatchObject({ view: { summary: 2 } });
  });
});
