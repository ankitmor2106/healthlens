"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, Clock, MailWarning } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { describedBy, Field } from "@/components/auth/field";
import { PasswordInput } from "@/components/auth/password-input";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import { usePublicConfig } from "@/lib/hooks/use-public-config";
import { completeSignIn } from "@/lib/post-login";
import { emailSchema } from "@/lib/validation";

export function LoginForm() {
  const t = useTranslations("auth");
  const tc = useTranslations("common");
  const params = useSearchParams();
  const next = params.get("next");
  const { data: config } = usePublicConfig();
  const [error, setError] = useState<unknown>(null);
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);
  const [resent, setResent] = useState(false);
  const [resending, setResending] = useState(false);

  const schema = z.object({
    email: emailSchema((k) => t(`validation.${k}`)),
    password: z.string().min(1, t("validation.passwordRequired")),
  });
  type Values = z.infer<typeof schema>;
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });

  async function onSubmit(values: Values) {
    setError(null);
    setUnverifiedEmail(null);
    setResent(false);
    try {
      await api.login(values.email.trim(), values.password);
      await completeSignIn(next);
    } catch (e) {
      if (isApiError(e)) {
        if (e.code === "email_not_verified") {
          setUnverifiedEmail(values.email.trim());
          return;
        }
        for (const f of e.fields) {
          if (f.field === "email" || f.field === "password") setFieldError(f.field, { message: f.message });
        }
      }
      setError(e);
    }
  }

  async function resend() {
    if (!unverifiedEmail) return;
    setResending(true);
    try {
      await api.resendVerification(unverifiedEmail);
    } finally {
      setResending(false);
      setResent(true);
    }
  }

  async function google() {
    try {
      const { url } = await api.googleOAuthUrl();
      window.location.assign(url);
    } catch (e) {
      setError(e);
    }
  }

  const locked = isApiError(error) && error.code === "account_locked";
  const message = isApiError(error) ? (locked ? t("login.locked") : error.message) : error ? tc("genericError") : null;

  return (
    <AuthCard
      title={t("login.title")}
      subtitle={t("login.subtitle")}
      footer={
        <>
          {t("login.noAccount")}{" "}
          <Link href={next ? `/register?next=${encodeURIComponent(next)}` : "/register"} className="font-semibold text-primary hover:underline">
            {t("login.createAccount")}
          </Link>
        </>
      }
    >
      {params.get("expired") ? (
        <Alert variant="info" className="mb-5">
          <Clock aria-hidden />
          <AlertDescription>{t("login.sessionExpired")}</AlertDescription>
        </Alert>
      ) : null}

      {unverifiedEmail ? (
        <Alert variant="warning" className="mb-5" role="alert">
          <MailWarning aria-hidden />
          <AlertTitle>{t("login.notVerified")}</AlertTitle>
          <AlertDescription>
            {resent ? (
              <p role="status">{t("login.resent")}</p>
            ) : (
              <Button variant="outline" size="sm" className="mt-2" onClick={resend} disabled={resending}>
                {t("login.resend")}
              </Button>
            )}
          </AlertDescription>
        </Alert>
      ) : null}

      {message ? (
        <Alert variant="destructive" className="mb-5" role="alert" data-testid="login-error">
          <AlertCircle aria-hidden />
          <AlertDescription className="text-foreground">{message}</AlertDescription>
        </Alert>
      ) : null}

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Field id="email" label={t("email")} error={errors.email?.message}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            inputMode="email"
            aria-invalid={Boolean(errors.email)}
            aria-describedby={describedBy("email", { error: Boolean(errors.email) })}
            {...register("email")}
          />
        </Field>
        <Field id="password" label={t("password")} error={errors.password?.message}>
          <PasswordInput
            id="password"
            autoComplete="current-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={describedBy("password", { error: Boolean(errors.password) })}
            {...register("password")}
          />
        </Field>
        <div className="flex justify-end">
          <Link href="/forgot-password" className="inline-flex min-h-11 items-center text-sm font-medium text-primary hover:underline">
            {t("login.forgot")}
          </Link>
        </div>
        <Button type="submit" className="w-full" size="lg" disabled={isSubmitting} data-testid="login-submit">
          {isSubmitting ? t("login.submitting") : t("login.submit")}
        </Button>
      </form>

      {config?.google_oauth_enabled ? (
        <>
          <div className="my-5 flex items-center gap-3 text-xs text-muted-foreground">
            <span className="h-px flex-1 bg-border" />
            {t("orContinueWith")}
            <span className="h-px flex-1 bg-border" />
          </div>
          <Button variant="outline" className="w-full" size="lg" onClick={google}>
            {t("google")}
          </Button>
        </>
      ) : null}
    </AuthCard>
  );
}
