import { expect, test } from "@playwright/test";
import { createVerifiedUser } from "./helpers";

test.describe("find care", () => {
  test.beforeEach(async ({ page }) => {
    await createVerifiedUser(page);
  });

  test("explains location use first, handles a denied permission and falls back to city/PIN (not-configured server)", async ({ page, context }) => {
    // Pretend the server has facility search configured so the location option is offered;
    // the real backend (no Google key) then answers the manual search with 503.
    await page.route("**/api/v1/config/public", async (route) => {
      const res = await route.fetch();
      const json = await res.json();
      await route.fulfill({ response: res, json: { ...json, facility_search_configured: true } });
    });
    await context.clearPermissions(); // geolocation not granted → the browser denies the request

    let geolocationCalledBeforeClick = false;
    await page.addInitScript(() => {
      const original = navigator.geolocation.getCurrentPosition.bind(navigator.geolocation);
      (window as unknown as { __geoCalls: number }).__geoCalls = 0;
      navigator.geolocation.getCurrentPosition = (success, error, options) => {
        (window as unknown as { __geoCalls: number }).__geoCalls += 1;
        // Simulate the user pressing "Block" on the permission prompt.
        if (error) error({ code: 1, message: "User denied Geolocation", PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError);
        else original(success, error, options);
      };
    });

    await page.goto("/find-care?type=urgent_care");
    const card = page.getByTestId("location-card");
    await expect(card).toContainText("rounded to about 100 m");
    geolocationCalledBeforeClick = (await page.evaluate(() => (window as unknown as { __geoCalls: number }).__geoCalls)) > 0;
    expect(geolocationCalledBeforeClick).toBe(false);

    await page.getByTestId("use-location").click();
    await expect(page.getByTestId("geo-error")).toHaveAttribute("data-kind", "denied");
    await expect(page.getByTestId("geo-error")).toContainText("Location permission was denied");
    await expect(page.getByTestId("manual-location")).toBeFocused();

    await page.getByTestId("manual-location").fill("Pune 411001");
    await page.getByTestId("manual-search").click();
    const notice = page.getByTestId("care-not-configured");
    await expect(notice).toContainText("Facility search is not configured on this server");
    await expect(notice.getByRole("link", { name: /Call 112/ })).toHaveAttribute("href", "tel:112");
    await expect(notice.getByTestId("google-maps-link")).toHaveAttribute(
      "href",
      "https://www.google.com/maps/search/?api=1&query=hospital%20near%20Pune%20411001",
    );
    await expect(page.getByTestId("facility-card")).toHaveCount(0);
  });

  test("with search unconfigured, never asks for location and offers Google Maps + 112", async ({ page }) => {
    await page.goto("/find-care?type=emergency");
    await expect(page.getByTestId("care-emergency-banner")).toContainText("call 112 first");
    await expect(page.getByTestId("care-emergency-banner").getByRole("link", { name: /Call 112/ })).toHaveAttribute("href", "tel:112");
    await expect(page.getByTestId("care-not-configured")).toBeVisible();
    await expect(page.getByTestId("use-location")).toHaveCount(0);
    await expect(page.getByText("Type a city or PIN code above to search Google Maps.")).toBeVisible();

    await page.getByTestId("manual-search").click();
    await expect(page.getByText("Enter a city or PIN code.")).toBeVisible();

    await page.getByTestId("manual-location").fill("Jaipur");
    await page.getByTestId("manual-search").click();
    await expect(page.getByTestId("google-maps-link")).toHaveAttribute("href", /query=hospital%20near%20Jaipur$/);
    await expect(page.getByTestId("google-maps-link")).toHaveAttribute("target", "_blank");
  });
});
