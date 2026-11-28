"use client";

import { useEffect, useState } from "react";
import { MotionConfig } from "framer-motion";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { isApiError } from "@/lib/api/client";
import { prefersDark } from "@/lib/preferences";

function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) => {
          // Never retry client errors (401/403/404/422…); retry transient failures twice.
          if (isApiError(error) && error.status > 0 && error.status < 500) return false;
          return failureCount < 2;
        },
      },
      mutations: { retry: false },
    },
  });
}

/** Keeps "match my device" theme in sync when the OS theme changes. */
function ThemeSync() {
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      const theme = document.documentElement.dataset.theme ?? "system";
      if (theme === "system") document.documentElement.classList.toggle("dark", prefersDark());
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return null;
}

export function AppProviders({ children, reducedMotion }: { children: React.ReactNode; reducedMotion: boolean }) {
  const [client] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={client}>
      <MotionConfig reducedMotion={reducedMotion ? "always" : "user"}>
        <ThemeSync />
        {children}
      </MotionConfig>
    </QueryClientProvider>
  );
}
