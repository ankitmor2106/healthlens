import { LOCALE_COOKIE, type AppLocale } from "@/i18n/config";
import type { ThemePreference } from "./api/types";

export const THEME_COOKIE = "hl_theme";
export const REDUCED_MOTION_COOKIE = "hl_rm";
const ONE_YEAR = 60 * 60 * 24 * 365;

function writeCookie(name: string, value: string): void {
  if (typeof document === "undefined") return;
  const secure = typeof location !== "undefined" && location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax${secure}`;
}

export function setLocaleCookie(locale: AppLocale): void {
  writeCookie(LOCALE_COOKIE, locale);
}

export function prefersDark(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Applies a theme to <html> immediately and remembers it for server rendering. */
export function applyTheme(theme: ThemePreference): void {
  writeCookie(THEME_COOKIE, theme);
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.classList.toggle("dark", theme === "dark" || (theme === "system" && prefersDark()));
}

export function applyReducedMotion(enabled: boolean): void {
  writeCookie(REDUCED_MOTION_COOKIE, enabled ? "1" : "0");
  if (typeof document === "undefined") return;
  if (enabled) document.documentElement.dataset.reducedMotion = "true";
  else delete document.documentElement.dataset.reducedMotion;
}

/** Inline script run before paint to avoid a flash of the wrong theme. */
export const THEME_BOOT_SCRIPT = `(function(){try{var m=document.cookie.match(/(?:^|; )${THEME_COOKIE}=([^;]+)/);var t=m?decodeURIComponent(m[1]):'system';var d=t==='dark'||(t!=='light'&&window.matchMedia('(prefers-color-scheme: dark)').matches);document.documentElement.classList.toggle('dark',d);document.documentElement.dataset.theme=t;}catch(e){}})();`;
