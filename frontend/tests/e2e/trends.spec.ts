import { expect, test } from "@playwright/test";
import { createVerifiedUser, uploadViaApi } from "./helpers";

test("trends page shows an empty state, then a lazy-loaded chart for repeated tests", async ({ page }) => {
  await createVerifiedUser(page);
  await page.goto("/trends");
  await expect(page.getByText("No trends yet")).toBeVisible();
  await expect(page.getByText("not a clinical judgement")).toBeVisible();

  // Both synthetic reports contain kidney-function tests, giving two points per analyte.
  await uploadViaApi(page, "synthetic-high-glucose.pdf");
  await uploadViaApi(page, "synthetic-critical-potassium.pdf");

  await page.goto("/trends");
  const potassium = page.getByTestId("trend-series").filter({ has: page.getByRole("heading", { name: /^Potassium/ }) });
  await expect(potassium).toBeVisible();
  await expect(potassium).toContainText("2 measurements");
  await expect(potassium.locator(".recharts-surface")).toBeVisible();
  await expect(potassium.getByRole("img", { name: /Line chart of Potassium/ })).toBeVisible();

  // Accessible table alternative with original (as printed) values.
  await potassium.getByRole("button", { name: "Show values as a table" }).click();
  await expect(potassium.getByRole("table")).toContainText("6.8");

  // Filter to a single test.
  await page.getByTestId("trends-filter").selectOption({ label: "Fasting Blood Glucose (mg/dL)" });
  await expect(page.getByTestId("trend-series")).toHaveCount(1);
  await expect(page.getByTestId("trend-series")).toContainText("Only one measurement so far");
});
