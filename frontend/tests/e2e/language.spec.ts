import { expect, test } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

test("visitors can switch the interface to Hindi from the header", async ({ page, context }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Understand your health. Know your next step.");

  await page.getByTestId("language-switcher").click();
  await page.getByTestId("language-option-hi").click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("अपने स्वास्थ्य को समझें। अपना अगला कदम जानें।");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  const cookies = await context.cookies();
  expect(cookies.find((c) => c.name === "NEXT_LOCALE")?.value).toBe("hi");
  // No locale prefix in URLs.
  expect(new URL(page.url()).pathname).toBe("/");

  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("अपने स्वास्थ्य को समझें। अपना अगला कदम जानें।");
});

test("signed-in users' language choice is saved to their profile and restored at sign-in", async ({ page, context }) => {
  const { email, password } = await createVerifiedUser(page);
  await page.goto("/settings");
  await page.getByTestId("settings-language-hi").click();
  await expect(page.getByRole("heading", { level: 1, name: "सेटिंग्स" })).toBeVisible();

  await expect
    .poll(async () => ((await (await page.request.get("/api/v1/profile")).json()) as { language: string }).language)
    .toBe("hi");

  // A fresh session (no cookies at all) adopts the profile language when signing in.
  await context.clearCookies();
  await page.goto("/login");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByLabel("Email address").fill(email);
  await page.locator("#password").fill(password);
  await page.getByTestId("login-submit").click();
  await page.waitForURL(/\/dashboard/);
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("फिर से स्वागत है");
});
