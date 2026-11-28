"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

/** True after hydration; false during SSR. Avoids hydration mismatches for client-only values. */
export function useMounted(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
