import { expect, test } from "@playwright/test";
import { createVerifiedUser, uploadViaApi } from "./helpers";

test("report history: search, open and delete with confirmation", async ({ page }) => {
  await createVerifiedUser(page);
  await uploadViaApi(page, "synthetic-high-glucose.pdf");
  await uploadViaApi(page, "synthetic-normal-cbc-lipid.pdf");

  await page.goto("/reports");
  await expect(page.getByTestId("reports-count")).toHaveText("2 reports");
  await expect(page.getByTestId("report-item")).toHaveCount(2);
  await expect(page.getByTestId("report-item").first().getByTestId("report-status")).toContainText("Analysed");

  // Search
  await page.getByTestId("reports-search").fill("glucose");
  await expect(page.getByTestId("report-item")).toHaveCount(1);
  await expect(page.getByTestId("report-item")).toContainText("synthetic-high-glucose.pdf");
  await expect(page).toHaveURL(/q=glucose/);

  await page.getByTestId("reports-search").fill("no-such-report");
  await expect(page.getByText("No reports match your filters")).toBeVisible();
  await page.getByTestId("reports-search").fill("");
  await expect(page.getByTestId("report-item")).toHaveCount(2);

  // Open
  await page.getByRole("link", { name: "Open synthetic-normal-cbc-lipid.pdf" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "synthetic-normal-cbc-lipid.pdf" })).toBeVisible();
  await page.goBack();

  // Delete (cancel first, then confirm)
  const target = page.getByTestId("report-item").filter({ hasText: "synthetic-high-glucose.pdf" });
  await target.getByTestId("report-delete").click();
  const dialog = page.getByTestId("delete-dialog");
  await expect(dialog).toContainText("Delete this report?");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("report-item")).toHaveCount(2);

  await target.getByTestId("report-delete").click();
  await page.getByTestId("confirm-delete").click();
  await expect(page.getByTestId("report-item")).toHaveCount(1);
  await expect(page.getByTestId("reports-count")).toHaveText("1 report");
  await expect(page.getByText("synthetic-high-glucose.pdf")).toHaveCount(0);
});
