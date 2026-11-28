import { expect, test } from "@playwright/test";
import { createVerifiedUser, expectNoHorizontalOverflow } from "./helpers";

test("mobile navigation via the bottom bar and the More sheet", async ({ page }) => {
  await createVerifiedUser(page, { displayName: "Mobile Tester" });
  await page.goto("/dashboard");

  const nav = page.getByTestId("mobile-nav");
  await expect(nav).toBeVisible();
  await expect(page.getByTestId("sidebar-toggle")).toBeHidden();
  await expect(page.getByText("Research prototype — not a medical device").first()).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await nav.getByRole("link", { name: "Reports" }).click();
  await expect(page).toHaveURL(/\/reports$/);
  await expect(nav.getByRole("link", { name: "Reports" })).toHaveAttribute("aria-current", "page");
  await expectNoHorizontalOverflow(page);

  await nav.getByRole("link", { name: "Upload" }).click();
  await expect(page.getByRole("heading", { name: "Upload a report" })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await nav.getByRole("link", { name: "Trends" }).click();
  await expect(page.getByRole("heading", { name: "Trends", exact: true })).toBeVisible();

  await page.getByTestId("mobile-more").click();
  const sheet = page.getByRole("dialog");
  await expect(sheet).toBeVisible();
  await sheet.getByRole("link", { name: "Find care" }).click();
  await expect(page.getByRole("heading", { name: "Find medical care", exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByTestId("mobile-more").click();
  await page.getByRole("dialog").getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "Settings", exact: true })).toBeVisible();

  // Touch targets in the bottom bar are at least 44px tall.
  const box = await nav.getByRole("link", { name: "Reports" }).boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
});

test("public landing page works at 320px without horizontal scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.getByRole("dialog").getByRole("link", { name: "How it works" })).toBeVisible();
});
