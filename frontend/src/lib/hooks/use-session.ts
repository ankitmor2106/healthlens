"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/endpoints";
import { readCookie, CSRF_COOKIE } from "@/lib/api/client";

/** The signed-in user (GET /auth/me). Redirects to /login if the session cannot be refreshed. */
export function useSession() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api.me(),
    staleTime: 5 * 60_000,
    select: (data) => data.user,
  });
}

export function useProfile(enabled = true) {
  return useQuery({ queryKey: ["profile"], queryFn: () => api.profile(), enabled, staleTime: 60_000 });
}

/** Client-side hint only (the readable CSRF cookie exists while a session exists). */
export function hasSessionHint(): boolean {
  return readCookie(CSRF_COOKIE) !== null;
}
