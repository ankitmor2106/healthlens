/**
 * Full-page navigation. Used deliberately (instead of the client router) after sign-in,
 * sign-out, session expiry and account deletion so every in-memory cache — including
 * another user's data — is discarded and server components re-render with fresh cookies.
 */
export function hardNavigate(path: string): void {
  if (typeof window === "undefined") return;
  window.location.assign(path);
}
