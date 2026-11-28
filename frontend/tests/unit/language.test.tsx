import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRouter } from "next/navigation";
import { changeLocale, LanguageSwitcher } from "@/components/layout/language-switcher";
import { api } from "@/lib/api/endpoints";
import type { Profile } from "@/lib/api/types";
import { messages, renderWithProviders } from "./test-utils";

function flatten(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" ? flatten(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("messages", () => {
  it("Hindi and English catalogues have exactly the same keys", () => {
    expect(flatten(messages.hi).sort()).toEqual(flatten(messages.en).sort());
  });

  it("Hindi strings are written in Devanagari (not left in English)", () => {
    const hiValues = flatten(messages.hi).length;
    const devanagari = JSON.stringify(messages.hi).match(/[ऀ-ॿ]/g)?.length ?? 0;
    expect(hiValues).toBeGreaterThan(500);
    expect(devanagari).toBeGreaterThan(10_000);
  });
});

describe("language switching", () => {
  // The mocked next/navigation (tests/unit/setup.ts) returns one shared router object.
  const router = () => (vi.mocked(useRouter) as unknown as () => { refresh: ReturnType<typeof vi.fn> })();
  beforeEach(() => {
    router().refresh.mockReset();
  });
  afterEach(() => vi.restoreAllMocks());

  it("stores the choice in the NEXT_LOCALE cookie and PATCHes the profile when signed in", async () => {
    const spy = vi.spyOn(api, "updateProfile").mockResolvedValue({ language: "hi" } as Profile);
    await changeLocale("hi", { signedIn: true });
    expect(document.cookie).toContain("NEXT_LOCALE=hi");
    expect(spy).toHaveBeenCalledWith({ language: "hi" }, { redirectOnAuthFailure: false });
  });

  it("only sets the cookie for signed-out visitors", async () => {
    const spy = vi.spyOn(api, "updateProfile");
    await changeLocale("en", { signedIn: false });
    expect(document.cookie).toContain("NEXT_LOCALE=en");
    expect(spy).not.toHaveBeenCalled();
  });

  it("keeps the cookie even if the profile update fails", async () => {
    vi.spyOn(api, "updateProfile").mockRejectedValue(new Error("offline"));
    await expect(changeLocale("hi", { signedIn: true })).resolves.toBeUndefined();
    expect(document.cookie).toContain("NEXT_LOCALE=hi");
  });

  it("the header switcher offers both languages and refreshes server-rendered text", async () => {
    const user = userEvent.setup();
    document.cookie = "hl_csrf=abc; Path=/";
    const spy = vi.spyOn(api, "updateProfile").mockResolvedValue({ language: "hi" } as Profile);
    renderWithProviders(<LanguageSwitcher />);
    const trigger = screen.getByTestId("language-switcher");
    expect(trigger).toHaveAccessibleName("Language: English");
    await user.click(trigger);
    await user.click(await screen.findByTestId("language-option-hi"));
    await waitFor(() => expect(router().refresh).toHaveBeenCalled());
    expect(document.cookie).toContain("NEXT_LOCALE=hi");
    expect(spy).toHaveBeenCalledWith({ language: "hi" }, { redirectOnAuthFailure: false });
  });

  it("labels the switcher in Hindi when the UI is Hindi", () => {
    renderWithProviders(<LanguageSwitcher />, { locale: "hi" });
    expect(screen.getByTestId("language-switcher")).toHaveAccessibleName("भाषा: हिन्दी");
  });
});
