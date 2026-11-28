import { expect, test, type Page } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

/**
 * The admin console is exercised with mocked admin API responses (test fixtures only), because
 * granting the admin role requires a database change outside the app. Shapes mirror
 * backend/app/api/v1/admin.py. The real backend still enforces the role on every endpoint.
 */
async function mockAdmin(page: Page) {
  await page.route("**/api/v1/auth/me", async (route) => {
    const res = await route.fetch();
    const json = await res.json();
    await route.fulfill({ response: res, json: { ...json, user: { ...json.user, role: "admin" } } });
  });
  const fixtures: Record<string, unknown> = {
    "/api/v1/admin/sources": {
      registry_version: "test-registry-1",
      sources: [
        {
          id: "test_source",
          name: "Test patient-education source",
          organization: "Test Organisation",
          license: "Test licence",
          reuse_terms: null,
          authority_tier: 2,
          evidence_category: "patient_education",
          enabled: true,
          blocked_reason: null,
          active_documents: 3,
        },
      ],
    },
    "/api/v1/admin/ingestion-jobs": [
      { id: "j1", source_id: "test_source", trigger: "manual", mode: "update_check", status: "completed", stats: { documents: 3 }, error: null, started_at: "2026-11-27T10:00:00Z", finished_at: "2026-11-27T10:01:00Z" },
    ],
    "/api/v1/admin/documents": [
      { id: "d1", title: "Test document", source_id: "test_source", url: null, status: "active", review_status: "source_verified", version: 1, license: null, evidence_category: "patient_education", associated_tests: ["potassium"], chunks: 4, last_reviewed_date: null, ingested_at: "2026-11-27T10:00:00Z" },
    ],
    "/api/v1/admin/clinical-rules": [
      { id: "crit.potassium.high", name: "Very high potassium", rule_type: "value", analyte_code: "potassium", active_version: 1, versions: [{ version: 1, ruleset_version: "demo-2026.11-1", review_status: "synthetic_demonstration", approved_by: null, population: "adult", definition: { operator: "ge", threshold: 6.2 }, created_at: "2026-11-27T10:00:00Z" }] },
    ],
    "/api/v1/admin/evaluations": [],
    "/api/v1/admin/system-health": {
      jobs_by_status: { completed: 5 },
      failures_last_24h: {},
      knowledge_documents: { active: 3 },
      embeddings: { "test-model": 12 },
      total_reports: 5,
      workflow_errors_last_24h: 0,
      note: "Aggregated counts only. No patient data is exposed to administrators.",
    },
  };
  await page.route("**/api/v1/admin/**", async (route) => {
    const url = new URL(route.request().url());
    const body = fixtures[url.pathname];
    if (route.request().method() === "POST") return route.fulfill({ status: 202, json: { status: "started" } });
    return body === undefined ? route.fulfill({ status: 404, json: { error: { code: "not_found", message: "Not found." } } }) : route.fulfill({ json: body });
  });
}

test("admin console: tabs, synthetic-rule labelling and aggregated health (mocked admin API)", async ({ page }) => {
  await createVerifiedUser(page);
  await mockAdmin(page);
  await page.goto("/dashboard");
  await expect(page.getByRole("link", { name: "Admin" })).toBeVisible();
  await page.getByRole("link", { name: "Admin" }).click();

  await expect(page.getByRole("heading", { name: "Administration" })).toBeVisible();
  await expect(page.getByText("Administrators never see patient reports or results.")).toBeVisible();
  await expect(page.getByText("Test patient-education source")).toBeVisible();

  await page.getByRole("tab", { name: "Clinical rules" }).click();
  await expect(page.getByText("Synthetic demonstration — not clinically validated").first()).toBeVisible();
  await expect(page.getByText("Very high potassium")).toBeVisible();

  await page.getByRole("tab", { name: "Ingestion" }).click();
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("Ingestion started.")).toBeVisible();

  await page.getByRole("tab", { name: "Document review" }).click();
  await page.getByRole("button", { name: "Review" }).click();
  await page.getByLabel("Reviewer name or role").fill("QA editor");
  await page.getByRole("button", { name: "Record review" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();

  await page.getByRole("tab", { name: "System health" }).click();
  await expect(page.getByText("Aggregated counts only. No patient data is exposed to administrators.")).toBeVisible();
});
