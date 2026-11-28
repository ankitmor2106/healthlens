import { api } from "./api/endpoints";
import { isLocale, LOCALE_COOKIE } from "@/i18n/config";
import { readCookie } from "./api/client";
import { applyReducedMotion, applyTheme, setLocaleCookie } from "./preferences";
import { safeNextPath } from "./format";
import { hardNavigate } from "./navigation";

/**
 * After a session is established: adopt the profile's saved language/theme/motion preferences,
 * then do a full navigation (fresh caches, server components re-rendered in the right locale).
 */
export async function completeSignIn(next: string | null | undefined): Promise<void> {
  try {
    const profile = await api.profile({ redirectOnAuthFailure: false });
    const current = readCookie(LOCALE_COOKIE);
    if (isLocale(profile.language) && profile.language !== current) setLocaleCookie(profile.language);
    if (profile.theme) applyTheme(profile.theme);
    applyReducedMotion(Boolean(profile.reduced_motion));
  } catch {
    // Preferences are a convenience; never block sign-in on them.
  }
  hardNavigate(safeNextPath(next));
}
