"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Loader2, ShieldAlert } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/endpoints";
import { completeSignIn } from "@/lib/post-login";

/** Parses Supabase tokens from the URL fragment (#access_token=…&refresh_token=…&type=…). */
export function parseAuthFragment(hash: string): {
  access_token: string | null;
  refresh_token: string | null;
  expires_in: number;
  type: string | null;
  error: string | null;
} {
  const params = new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash);
  const expires = Number(params.get("expires_in"));
  return {
    access_token: params.get("access_token"),
    refresh_token: params.get("refresh_token"),
    expires_in: Number.isFinite(expires) && expires > 0 ? expires : 3600,
    type: params.get("type"),
    error: params.get("error_description") ?? params.get("error"),
  };
}

export function AuthCallback() {
  const t = useTranslations("auth.callback");
  const tl = useTranslations("auth.login");
  const router = useRouter();
  const search = useSearchParams();
  const [failed, setFailed] = useState(false);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const frag = parseAuthFragment(window.location.hash);
    // Remove tokens from the address bar and history immediately.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    const next = search.get("next");
    async function adopt() {
      try {
        if (frag.error || !frag.access_token || !frag.refresh_token) throw new Error("missing_tokens");
        await api.adoptSession(frag.access_token, frag.refresh_token, frag.expires_in);
        if (frag.type === "recovery") {
          router.replace("/reset-password");
          return;
        }
        await completeSignIn(next);
      } catch {
        setFailed(true);
      }
    }
    void adopt();
  }, [router, search]);

  if (failed) {
    return (
      <AuthCard
        title={t("failedTitle")}
        icon={
          <span className="flex size-12 items-center justify-center rounded-full bg-emergency-soft text-emergency-strong">
            <ShieldAlert className="size-6" aria-hidden />
          </span>
        }
      >
        <p role="alert">{t("failedBody")}</p>
        <Button asChild className="mt-5">
          <Link href="/login">{tl("submit")}</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t("title")}>
      <p role="status" className="flex items-center gap-3">
        <Loader2 className="size-5 animate-spin text-primary" aria-hidden />
        {t("working")}
      </p>
    </AuthCard>
  );
}
