import { expect, test } from "@playwright/test";
import { latestToken, PASSWORD, uniqueEmail } from "./helpers";

test.describe("authentication", () => {
  test("register → verify email via the dev mailbox → sign out → sign in", async ({ page }) => {
    const email = uniqueEmail("signup");

    await page.goto("/register");
    await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
    await page.getByLabel("Your name").fill("Asha Test");
    await page.getByLabel("Email address").fill(email);
    await page.locator("#password").fill(PASSWORD);

    // Consents are required.
    await page.getByTestId("register-submit").click();
    await expect(page.getByText("Please accept this to continue.").first()).toBeVisible();
    await page.getByTestId("consent-accept_terms").click();
    await page.getByTestId("consent-accept_privacy").click();
    await page.getByTestId("consent-acknowledge_research_prototype").click();
    await page.getByTestId("register-submit").click();

    await expect(page.getByTestId("register-check-email")).toContainText(email);

    // Signing in before verification is refused with a clear message.
    await page.goto("/login");
    await page.getByLabel("Email address").fill(email);
    await page.locator("#password").fill(PASSWORD);
    await page.getByTestId("login-submit").click();
    await expect(page.getByText("Please verify your email address before signing in.")).toBeVisible();

    const token = await latestToken(page.request, email);
    await page.goto(`/verify-email?token=${token}`);
    await expect(page.getByTestId("verify-success")).toBeVisible();
    await page.waitForURL(/\/dashboard/);
    await expect(page.getByRole("heading", { name: "Welcome back, Asha Test" })).toBeVisible();

    // Sign out from the account menu.
    await page.getByTestId("account-menu").click();
    await page.getByTestId("sign-out").click();
    await page.waitForURL(/\/login/);

    // Protected pages redirect to login with ?next=
    await page.goto("/reports");
    await expect(page).toHaveURL(/\/login\?next=%2Freports/);

    // Wrong password shows the backend's safe message.
    await page.getByLabel("Email address").fill(email);
    await page.locator("#password").fill("wrong-password-1");
    await page.getByTestId("login-submit").click();
    await expect(page.getByTestId("login-error")).toContainText("Incorrect email or password.");

    await page.locator("#password").fill(PASSWORD);
    await page.getByTestId("login-submit").click();
    await page.waitForURL(/\/reports/);
    await expect(page.getByRole("heading", { name: "Your reports" })).toBeVisible();
  });

  test("non-admin users see an access-restricted state on /admin and no admin nav", async ({ page }) => {
    const { createVerifiedUser } = await import("./helpers");
    await createVerifiedUser(page);
    await page.goto("/admin");
    await expect(page.getByText("Access restricted")).toBeVisible();
    await expect(page.getByRole("link", { name: "Admin" })).toHaveCount(0);
  });
});
