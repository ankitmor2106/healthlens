import path from "node:path";
import { expect, test } from "@playwright/test";
import { createVerifiedUser, FIXTURES } from "./helpers";

test.describe("upload → processing → results", () => {
  test.beforeEach(async ({ page }) => {
    await createVerifiedUser(page);
  });

  test("uploads a synthetic report, follows processing and shows the full analysis", async ({ page }) => {
    await page.goto("/upload");
    await expect(page.getByRole("heading", { name: "Upload a report" })).toBeVisible();
    await page.getByTestId("file-input").setInputFiles(path.join(FIXTURES, "synthetic-high-glucose.pdf"));
    await expect(page.getByTestId("file-preview")).toContainText("synthetic-high-glucose.pdf");

    // Consent is required before upload.
    await page.getByTestId("upload-submit").click();
    await expect(page.getByText("Please give consent to process this report.")).toBeVisible();
    await page.getByTestId("consent-checkbox").click();
    await page.getByTestId("upload-submit").click();

    // Processing page with the real stage list, then automatic redirect to results.
    await page.waitForURL(/\/reports\/[\w-]+\/processing/);
    await expect(page.getByTestId("stage-list").or(page.getByTestId("analysis-page"))).toBeVisible();
    await page.waitForURL(/\/reports\/[\w-]+$/, { timeout: 60_000 });

    const analysis = page.getByTestId("analysis-page");
    await expect(analysis).toHaveAttribute("data-status", "completed");
    await expect(page.getByRole("heading", { level: 1, name: "synthetic-high-glucose.pdf" })).toBeVisible();
    await expect(page.getByTestId("urgency-summary")).toContainText("Medical review recommended");
    await expect(page.getByTestId("urgency-summary")).toContainText("State 2 of 5");
    await expect(page.getByTestId("next-action")).toBeVisible();
    await expect(page.getByTestId("emergency-banner")).toHaveCount(0);

    // Results table with original values, reference intervals and verification badges.
    const table = page.getByTestId("results-table");
    await expect(table).toBeVisible();
    const glucoseRow = table.getByTestId("result-row").filter({ hasText: "Fasting Blood Glucose" });
    await expect(glucoseRow).toContainText("142");
    await expect(glucoseRow).toContainText("70 - 100");
    await expect(glucoseRow).toContainText("Above range");
    await expect(glucoseRow.getByTestId("verification-badge")).toContainText("Verified");

    // Citation chips expand the source with its review-status label.
    await page.getByTestId("citation-chip").first().click();
    await expect(page.getByText("Source-verified (not clinician-reviewed)").first()).toBeVisible();

    // Labelling, limitations and disclaimer are always present.
    await expect(page.getByTestId("extractive-label")).toHaveText("Explanations assembled from approved sources without an AI model");
    await expect(page.getByTestId("limitations")).not.toBeEmpty();
    await expect(page.getByTestId("prototype-disclaimer")).toContainText("research prototype");
    await expect(page.getByTestId("download-pdf")).toBeEnabled();

    // Downloads go through the authenticated API and keep the server's file name.
    const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-pdf").click()]);
    expect(pdf.suggestedFilename()).toMatch(/^healthlens-analysis-[0-9a-f]{8}\.pdf$/);
    const [json] = await Promise.all([page.waitForEvent("download"), page.getByTestId("download-json").click()]);
    expect(json.suggestedFilename()).toMatch(/\.json$/);

    // The original report opens in a new tab via a short-lived signed URL.
    // (Headless Chromium has no PDF viewer, so assert on the authenticated file response.)
    const [popup, fileResponse] = await Promise.all([
      page.context().waitForEvent("page"),
      page.context().waitForEvent("response", (r) => r.url().includes("/api/v1/files/")),
      page.getByTestId("view-original").click(),
    ]);
    expect(fileResponse.status()).toBe(200);
    expect(fileResponse.headers()["content-type"]).toContain("application/pdf");
    await popup.close();

    // Symptom check: reporting chest pain escalates to a possible emergency immediately.
    await expect(page.getByTestId("symptom-check")).toBeVisible();
    await page.getByTestId("symptom-chest_pain").click();
    await page.getByTestId("symptom-submit").click();
    const banner = page.getByTestId("emergency-banner");
    await expect(banner).toBeVisible();
    await expect(banner).toHaveAttribute("role", "alert");
    await expect(banner.getByTestId("call-emergency")).toHaveAttribute("href", "tel:112");
    await expect(page.getByTestId("symptom-check-done")).toBeVisible();
    await expect(banner.getByTestId("find-care-from-banner")).toHaveAttribute("href", /\/find-care\?type=emergency&report=/);
  });

  test("a critical value shows the emergency banner with a call button", async ({ page }) => {
    await page.goto("/upload");
    await page.getByTestId("file-input").setInputFiles(path.join(FIXTURES, "synthetic-critical-potassium.pdf"));
    await page.getByTestId("consent-checkbox").click();
    await page.getByTestId("upload-submit").click();
    await page.waitForURL(/\/reports\/[\w-]+$/, { timeout: 60_000 });
    const banner = page.getByTestId("emergency-banner");
    await expect(banner).toBeVisible();
    await expect(banner).toContainText("Possible emergency");
    await expect(banner.getByRole("link", { name: /Call 112 now/ })).toHaveAttribute("href", "tel:112");
    await expect(page.getByTestId("finding").first()).toContainText("Critical value");
    await expect(page.getByText("Diet and lifestyle information is hidden until you have been medically reviewed.")).toBeVisible();
    await expect(page.getByTestId("find-care-link")).toBeVisible();
  });

  test("rejects unsupported files on the client before uploading", async ({ page }) => {
    await page.goto("/upload");
    await page.getByTestId("file-input").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
    await expect(page.getByText("Only PDF, JPG and PNG files are supported.")).toBeVisible();
  });
});
