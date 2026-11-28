"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { describedBy, Field } from "@/components/auth/field";
import { PasswordInput } from "@/components/auth/password-input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import { hasSessionHint } from "@/lib/hooks/use-session";
import { useMounted } from "@/lib/hooks/use-mounted";
import { newPasswordSchema } from "@/lib/validation";

export function ResetPasswordForm() {
  const t = useTranslations("auth");
  const tc = useTranslations("common");
  const params = useSearchParams();
  const token = params.get("token");
  const mounted = useMounted();
  // Local provider: ?token=… ; Supabase recovery: arrives via /auth/callback with a session.
  const canReset = Boolean(token) || (mounted && hasSessionHint());
  const [done, setDone] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const v = (k: "email" | "passwordLength" | "passwordMix" | "passwordRequired" | "nameLength") => t(`validation.${k}`);
  const schema = z
    .object({ password: newPasswordSchema(v), confirm: z.string() })
    .refine((x) => x.password === x.confirm, { message: t("reset.mismatch"), path: ["confirm"] });
  type Values = z.infer<typeof schema>;
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: "", confirm: "" } });

  async function onSubmit(values: Values) {
    setError(null);
    try {
      await api.resetPassword(values.password, token);
      setDone(true);
    } catch (e) {
      if (isApiError(e) && e.code === "weak_password") {
        setFieldError("password", { message: e.message });
        return;
      }
      setError(e);
    }
  }

  const loginLink = (
    <Link href="/login" className="font-semibold text-primary hover:underline">
      {t("login.submit")}
    </Link>
  );

  if (done) {
    return (
      <AuthCard
        title={t("reset.successTitle")}
        icon={
          <span className="flex size-12 items-center justify-center rounded-full bg-success-soft text-success-strong">
            <CheckCircle2 className="size-6" aria-hidden />
          </span>
        }
        footer={loginLink}
      >
        <p role="status">{t("reset.successBody")}</p>
      </AuthCard>
    );
  }

  if (mounted && !canReset) {
    return (
      <AuthCard title={t("reset.title")} footer={loginLink}>
        <Alert variant="warning" role="alert">
          <AlertCircle aria-hidden />
          <AlertDescription className="text-foreground">{t("reset.missingToken")}</AlertDescription>
        </Alert>
        <Button asChild variant="outline" className="mt-4">
          <Link href="/forgot-password">{t("forgot.submit")}</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t("reset.title")} subtitle={t("reset.subtitle")} footer={loginLink}>
      {error ? (
        <Alert variant="destructive" className="mb-5" role="alert">
          <AlertCircle aria-hidden />
          <AlertDescription className="text-foreground">{isApiError(error) ? error.message : tc("genericError")}</AlertDescription>
        </Alert>
      ) : null}
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Field id="password" label={t("newPassword")} hint={t("passwordHint")} error={errors.password?.message}>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={describedBy("password", { hint: true, error: Boolean(errors.password) })}
            {...register("password")}
          />
        </Field>
        <Field id="confirm" label={t("confirmPassword")} error={errors.confirm?.message}>
          <PasswordInput
            id="confirm"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.confirm)}
            aria-describedby={describedBy("confirm", { error: Boolean(errors.confirm) })}
            {...register("confirm")}
          />
        </Field>
        <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? t("reset.submitting") : t("reset.submit")}
        </Button>
      </form>
    </AuthCard>
  );
}
