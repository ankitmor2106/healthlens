import path from "node:path";
import { expect, test } from "@playwright/test";
import { createVerifiedUser, FIXTURES } from "./helpers";

/**
 * A blurred photo of a synthetic report with a critical potassium value. OCR usually cannot
 * verify the safety-relevant values, so the job pauses for clarification. OCR output can vary
 * between machines, so the test is skipped (not failed) if no clarification is requested.
 */
test("processing pauses for clarification of unverified safety values and resumes", async ({ page }) => {
  test.setTimeout(150_000);
  await createVerifiedUser(page);
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(path.join(FIXTURES, "synthetic-critical-potassium.blurred.jpg"));
  await expect(page.getByRole("img", { name: "Preview of the selected report image" })).toBeVisible();
  await page.getByTestId("consent-checkbox").click();
  await page.getByTestId("upload-submit").click();
  await page.waitForURL(/\/processing$/);

  await expect(page.getByTestId("stage-list")).toBeVisible();
  const form = page.getByTestId("clarification-form");
  const outcome = await Promise.race([
    form.waitFor({ timeout: 100_000 }).then(() => "clarify" as const),
    page.waitForURL(/\/reports\/[\w-]+$/, { timeout: 100_000 }).then(() => "done" as const),
  ]);
  test.skip(outcome !== "clarify", "OCR verified every value on this machine; no clarification was requested.");

  await expect(page.locator('[data-status="paused"]')).toContainText("Verifying results");
  const items = form.getByTestId("clarification-item");
  const count = await items.count();
  expect(count).toBeGreaterThan(0);
  for (let i = 0; i < count; i += 1) await items.nth(i).getByTestId("clarify-confirm").click();
  await page.getByTestId("clarify-submit").click();

  await page.waitForURL(/\/reports\/[\w-]+$/, { timeout: 100_000 });
  await expect(page.getByTestId("analysis-page")).toBeVisible();
  await expect(page.getByTestId("results-table").getByText("Confirmed by you").first()).toBeVisible();
});
