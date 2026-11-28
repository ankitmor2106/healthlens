"use client";

import { useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, MailCheck } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { describedBy, Field } from "@/components/auth/field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import { emailSchema } from "@/lib/validation";

export function ForgotPasswordForm() {
  const t = useTranslations("auth");
  const tc = useTranslations("common");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const schema = z.object({ email: emailSchema((k) => t(`validation.${k}`)) });
  type Values = z.infer<typeof schema>;
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "" } });

  async function onSubmit(values: Values) {
    setError(null);
    try {
      await api.forgotPassword(values.email.trim());
      setSent(true);
    } catch (e) {
      setError(e);
    }
  }

  const backLink = (
    <Link href="/login" className="font-semibold text-primary hover:underline">
      {t("forgot.backToLogin")}
    </Link>
  );

  if (sent) {
    return (
      <AuthCard
        title={t("forgot.sentTitle")}
        icon={
          <span className="flex size-12 items-center justify-center rounded-full bg-primary-soft text-primary">
            <MailCheck className="size-6" aria-hidden />
          </span>
        }
        footer={backLink}
      >
        <p role="status" className="text-[15px] leading-relaxed">
          {t("forgot.sentBody")}
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t("forgot.title")} subtitle={t("forgot.subtitle")} footer={backLink}>
      {error ? (
        <Alert variant="destructive" className="mb-5" role="alert">
          <AlertCircle aria-hidden />
          <AlertDescription className="text-foreground">{isApiError(error) ? error.message : tc("genericError")}</AlertDescription>
        </Alert>
      ) : null}
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Field id="email" label={t("email")} error={errors.email?.message}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            aria-invalid={Boolean(errors.email)}
            aria-describedby={describedBy("email", { error: Boolean(errors.email) })}
            {...register("email")}
          />
        </Field>
        <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? t("forgot.submitting") : t("forgot.submit")}
        </Button>
      </form>
    </AuthCard>
  );
}
