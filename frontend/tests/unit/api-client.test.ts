import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, buildUrl, refreshSession, setAuthFailureHandler } from "@/lib/api/client";
import { jsonResponse } from "./test-utils";

const fetchMock = vi.fn<typeof fetch>();

function headersOf(call: unknown[]): Record<string, string> {
  return ((call[1] as RequestInit | undefined)?.headers ?? {}) as Record<string, string>;
}

describe("api client", () => {
  const onAuthFailure = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    setAuthFailureHandler(onAuthFailure);
    onAuthFailure.mockReset();
    document.cookie = "hl_csrf=csrf-token-1; Path=/";
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    setAuthFailureHandler(null);
  });

  it("sends same-origin requests with credentials and no CSRF header on GET", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ok: true }));
    await apiRequest("/profile");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/profile");
    expect(init?.credentials).toBe("include");
    expect(headersOf(fetchMock.mock.calls[0])["X-CSRF-Token"]).toBeUndefined();
  });

  it("adds the X-CSRF-Token header from the hl_csrf cookie on every non-GET request", async () => {
    fetchMock.mockImplementation(async () => jsonResponse({ ok: true }));
    await apiRequest("/consents", { method: "POST", json: { consent_type: "ai_processing", granted: false } });
    await apiRequest("/profile", { method: "PATCH", json: { theme: "dark" } });
    await apiRequest("/reports/1", { method: "DELETE" });
    for (const call of fetchMock.mock.calls) {
      expect(headersOf(call)["X-CSRF-Token"]).toBe("csrf-token-1");
      expect((call[1] as RequestInit).credentials).toBe("include");
    }
    expect(headersOf(fetchMock.mock.calls[0])["Content-Type"]).toBe("application/json");
    expect((fetchMock.mock.calls[0][1] as RequestInit).body).toBe(JSON.stringify({ consent_type: "ai_processing", granted: false }));
  });

  it("refreshes once on token_expired and retries with the rotated CSRF token", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: "token_expired", message: "Session expired." } }, 401))
      .mockImplementationOnce(async () => {
        document.cookie = "hl_csrf=csrf-token-2; Path=/";
        return jsonResponse({ user: null }, 200);
      })
      .mockResolvedValueOnce(jsonResponse({ id: "p1" }));

    const data = await apiRequest<{ id: string }>("/profile", { method: "PATCH", json: { theme: "light" } });
    expect(data).toEqual({ id: "p1" });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/auth/refresh");
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("POST");
    expect(headersOf(fetchMock.mock.calls[1])["X-CSRF-Token"]).toBe("csrf-token-1");
    expect(headersOf(fetchMock.mock.calls[2])["X-CSRF-Token"]).toBe("csrf-token-2");
    expect(onAuthFailure).not.toHaveBeenCalled();
  });

  it.each(["not_authenticated", "invalid_token"])("also refreshes on %s", async (code) => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code, message: "x" } }, 401))
      .mockResolvedValueOnce(jsonResponse({}, 200))
      .mockResolvedValueOnce(jsonResponse({ ok: 1 }));
    await expect(apiRequest("/reports")).resolves.toEqual({ ok: 1 });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("redirects to login with the current path when the refresh fails", async () => {
    window.history.replaceState(null, "", "/reports/abc?tab=1");
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: "token_expired", message: "Session expired." } }, 401))
      .mockResolvedValueOnce(jsonResponse({ error: { code: "session_expired", message: "Please sign in." } }, 401));

    await expect(apiRequest("/reports/abc")).rejects.toMatchObject({ code: "token_expired", status: 401 });
    expect(onAuthFailure).toHaveBeenCalledWith("/reports/abc?tab=1");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not redirect when redirectOnAuthFailure is false", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: "not_authenticated", message: "x" } }, 401))
      .mockResolvedValueOnce(jsonResponse({ error: { code: "session_expired", message: "x" } }, 401));
    await expect(apiRequest("/auth/me", { redirectOnAuthFailure: false })).rejects.toBeInstanceOf(ApiError);
    expect(onAuthFailure).not.toHaveBeenCalled();
  });

  it("never tries to refresh for auth endpoints (e.g. wrong password)", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ error: { code: "invalid_credentials", message: "Incorrect email or password." } }, 401));
    await expect(apiRequest("/auth/login", { method: "POST", json: {} })).rejects.toMatchObject({
      code: "invalid_credentials",
      message: "Incorrect email or password.",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(onAuthFailure).not.toHaveBeenCalled();
  });

  it("does not refresh for other 401 codes", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ error: { code: "invalid_file_token", message: "Invalid file link." } }, 401));
    await expect(apiRequest("/files/x")).rejects.toMatchObject({ code: "invalid_file_token" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shares a single refresh between concurrent 401s", async () => {
    let refreshCalls = 0;
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        await new Promise((r) => setTimeout(r, 5));
        return jsonResponse({}, 200);
      }
      const attempt = fetchMock.mock.calls.filter((c) => String(c[0]) === url).length;
      return attempt === 1 ? jsonResponse({ error: { code: "token_expired", message: "x" } }, 401) : jsonResponse({ url });
    });
    const results = await Promise.all([apiRequest("/a"), apiRequest("/b"), apiRequest("/c")]);
    expect(results).toHaveLength(3);
    expect(refreshCalls).toBe(1);
  });

  it("exposes validation field errors and correlation ids", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: {
            code: "validation_failed",
            message: "Some information is missing or invalid.",
            details: { fields: [{ field: "email", message: "value is not a valid email address" }] },
            correlation_id: "abc123",
          },
        },
        422,
      ),
    );
    const err = (await apiRequest("/auth/register", { method: "POST", json: {} }).catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(err.fields).toEqual([{ field: "email", message: "value is not a valid email address" }]);
    expect(err.correlationId).toBe("abc123");
  });

  it("retries once when the Next.js proxy (not the API) fails with a non-JSON 5xx", async () => {
    fetchMock
      .mockResolvedValueOnce(new Response("Internal Server Error", { status: 500, headers: { "Content-Type": "text/plain" } }))
      .mockResolvedValueOnce(jsonResponse({ facilities: [] }));
    await expect(apiRequest("/medical-care/search", { method: "POST", json: { care_type: "routine" } })).resolves.toEqual({ facilities: [] });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not retry JSON errors from the API", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ error: { code: "facility_search_not_configured", message: "Not configured." } }, 503));
    await expect(apiRequest("/medical-care/search", { method: "POST", json: {} })).rejects.toMatchObject({
      code: "facility_search_not_configured",
      status: 503,
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("maps network failures to a friendly error", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(apiRequest("/reports")).rejects.toMatchObject({ code: "network_error", status: 0 });
  });

  it("returns undefined for 204 responses", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(apiRequest("/reports/1", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("refreshSession reports failure without throwing", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    await expect(refreshSession()).resolves.toBe(false);
  });

  it("builds query strings without empty values", () => {
    expect(buildUrl("/reports", { page: 2, q: "", status: undefined, sort: "created_desc" })).toBe("/api/v1/reports?page=2&sort=created_desc");
  });
});
