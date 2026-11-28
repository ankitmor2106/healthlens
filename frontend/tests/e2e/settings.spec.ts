import { expect, test } from "@playwright/test";
import { createVerifiedUser, uploadViaApi } from "./helpers";

test("settings: dark theme and reduced motion persist across reloads", async ({ page }) => {
  await createVerifiedUser(page);
  await page.goto("/settings");
  await page.getByTestId("theme-dark").click();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await page.getByTestId("reduced-motion").click();
  await expect(page.locator("html")).toHaveAttribute("data-reduced-motion", "true");
  await expect
    .poll(async () => (await (await page.request.get("/api/v1/profile")).json()) as { theme: string; reduced_motion: boolean })
    .toMatchObject({ theme: "dark", reduced_motion: true });
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/\bdark\b/);
  await expect(page.locator("html")).toHaveAttribute("data-reduced-motion", "true");
  await page.getByTestId("theme-light").click();
  await expect(page.locator("html")).not.toHaveClass(/\bdark\b/);
});

test("privacy: revoke AI processing and delete all medical data with typed confirmation", async ({ page }) => {
  await createVerifiedUser(page);
  await uploadViaApi(page, "synthetic-normal-cbc-lipid.pdf");
  await page.goto("/settings/privacy");

  const ai = page.getByTestId("consent-row-ai_processing");
  await expect(ai).toContainText("Not granted");
  await page.getByTestId("consent-toggle-ai_processing").click();
  await expect(ai).toContainText("Granted");
  await page.getByTestId("consent-toggle-ai_processing").click();
  await expect(ai).toContainText("Not granted");

  await page.getByTestId("delete-medical").click();
  const dialog = page.getByTestId("confirm-delete-dialog");
  await expect(dialog).toBeVisible();
  await expect(page.getByTestId("delete-confirm-submit")).toBeDisabled();
  await page.getByTestId("delete-confirm-input").fill("delete");
  await expect(page.getByTestId("delete-confirm-submit")).toBeDisabled();
  await page.getByTestId("delete-confirm-input").fill("DELETE");
  await page.getByTestId("delete-confirm-submit").click();
  await expect(dialog).toContainText("1 report deleted.");
  await dialog.getByRole("button", { name: "Close" }).first().click();

  await page.goto("/reports");
  await expect(page.getByText("No reports yet")).toBeVisible();
});
