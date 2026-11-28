"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { CheckCircle2, Loader2, MailX } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/endpoints";
import { completeSignIn } from "@/lib/post-login";

type State = "verifying" | "success" | "already" | "failed" | "missing";

export function VerifyEmail() {
  const t = useTranslations("auth");
  const params = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<State>(token ? "verifying" : "missing");
  const [email, setEmail] = useState("");
  const [resent, setResent] = useState(false);
  const started = useRef(false);

  useEffect(() => {
    // Tokens are single-use: guard against double invocation (React Strict Mode).
    if (!token || started.current) return;
    started.current = true;
    api
      .verifyEmail(token)
      .then(async (res) => {
        if (res.user) {
          setState("success");
          await new Promise((r) => setTimeout(r, 900));
          await completeSignIn("/dashboard");
        } else {
          setState("already");
        }
      })
      .catch(() => setState("failed"));
  }, [token]);

  async function resend(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim()) return;
    try {
      await api.resendVerification(email.trim());
    } finally {
      setResent(true);
    }
  }

  if (state === "verifying") {
    return (
      <AuthCard title={t("verify.title")}>
        <p role="status" className="flex items-center gap-3 text-[15px]">
          <Loader2 className="size-5 animate-spin text-primary" aria-hidden />
          {t("verify.verifying")}
        </p>
      </AuthCard>
    );
  }

  if (state === "success" || state === "already") {
    return (
      <AuthCard
        title={t(state === "success" ? "verify.successTitle" : "verify.alreadyTitle")}
        icon={
          <span className="flex size-12 items-center justify-center rounded-full bg-success-soft text-success-strong">
            <CheckCircle2 className="size-6" aria-hidden />
          </span>
        }
      >
        <p role="status" data-testid="verify-success">
          {t(state === "success" ? "verify.successBody" : "verify.alreadyBody")}
        </p>
        <Button asChild className="mt-5">
          <Link href={state === "success" ? "/dashboard" : "/login"}>{state === "success" ? t("verify.goToDashboard") : t("login.submit")}</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title={t("verify.failedTitle")}
      icon={
        <span className="flex size-12 items-center justify-center rounded-full bg-emergency-soft text-emergency-strong">
          <MailX className="size-6" aria-hidden />
        </span>
      }
      footer={
        <Link href="/login" className="font-semibold text-primary hover:underline">
          {t("login.submit")}
        </Link>
      }
    >
      <p role="alert">{state === "missing" ? t("verify.missingToken") : t("verify.failedBody")}</p>
      {resent ? (
        <p role="status" className="mt-4 text-sm font-medium text-success-strong">
          {t("register.resent")}
        </p>
      ) : (
        <form onSubmit={resend} className="mt-5 space-y-3">
          <Label htmlFor="resend-email">{t("verify.resendLabel")}</Label>
          <Input id="resend-email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Button type="submit" variant="outline">
            {t("register.resend")}
          </Button>
        </form>
      )}
    </AuthCard>
  );
}
