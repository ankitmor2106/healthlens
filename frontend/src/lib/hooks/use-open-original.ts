"use client";

import { useState } from "react";
import { api } from "@/lib/api/endpoints";

/**
 * Opens the original report via a short-lived signed URL in a new tab. A blank tab is opened
 * synchronously inside the click handler (so pop-up blockers allow it), then navigated once
 * the URL arrives.
 */
export function useOpenOriginal(reportId: string) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function open() {
    setError(null);
    setPending(true);
    const win = typeof window !== "undefined" ? window.open("", "_blank") : null;
    try {
      const { url } = await api.originalFileLink(reportId);
      if (win) {
        win.opener = null;
        win.location.href = url;
      } else {
        window.location.assign(url);
      }
    } catch (e) {
      win?.close();
      setError(e);
    } finally {
      setPending(false);
    }
  }

  return { open, pending, error };
}
