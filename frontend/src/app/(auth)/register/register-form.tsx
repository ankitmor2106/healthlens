"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, MailCheck } from "lucide-react";
import { AuthCard } from "@/components/auth/auth-card";
import { describedBy, Field } from "@/components/auth/field";
import { PasswordInput } from "@/components/auth/password-input";
import { FieldMessage } from "@/components/common/form-error";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import { completeSignIn } from "@/lib/post-login";
import { emailSchema, newPasswordSchema } from "@/lib/validation";

const CONSENTS = [
  { name: "accept_terms", key: "acceptTerms", href: "/terms" },
  { name: "accept_privacy", key: "acceptPrivacy", href: "/privacy" },
  { name: "acknowledge_research_prototype", key: "acknowledgePrototype", href: "/medical-limitations" },
] as const;

export function RegisterForm() {
  const t = useTranslations("auth");
  const tc = useTranslations("common");
  const locale = useLocale();
  const params = useSearchParams();
  const [error, setError] = useState<unknown>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [resent, setResent] = useState(false);

  const v = (k: "email" | "passwordLength" | "passwordMix" | "passwordRequired" | "nameLength") => t(`validation.${k}`);
  const mustAccept = z.boolean().refine((x) => x, t("register.consentRequired"));
  const schema = z.object({
    display_name: z.string().trim().max(120, v("nameLength")),
    email: emailSchema(v),
    password: newPasswordSchema(v),
    accept_terms: mustAccept,
    accept_privacy: mustAccept,
    acknowledge_research_prototype: mustAccept,
  });
  type Values = z.infer<typeof schema>;

  const {
    register,
    control,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      display_name: "",
      email: "",
      password: "",
      accept_terms: false,
      accept_privacy: false,
      acknowledge_research_prototype: false,
    },
  });

  async function onSubmit(values: Values) {
    setError(null);
    try {
      const res = await api.register({
        ...values,
        email: values.email.trim(),
        display_name: values.display_name || null,
        language: locale,
      });
      if (res.user && !res.requires_email_verification) {
        await completeSignIn(params.get("next"));
        return;
      }
      setSentTo(values.email.trim());
    } catch (e) {
      if (isApiError(e)) {
        if (e.code === "weak_password") {
          setFieldError("password", { message: e.message });
          return;
        }
        let mapped = false;
        for (const f of e.fields) {
          const name = f.field as keyof Values;
          if (name in values) {
            setFieldError(name, { message: f.message });
            mapped = true;
          }
        }
        if (mapped) return;
      }
      setError(e);
    }
  }

  async function resend() {
    if (!sentTo) return;
    try {
      await api.resendVerification(sentTo);
    } finally {
      setResent(true);
    }
  }

  if (sentTo) {
    return (
      <AuthCard
        title={t("register.checkEmailTitle")}
        icon={
          <span className="flex size-12 items-center justify-center rounded-full bg-primary-soft text-primary">
            <MailCheck className="size-6" aria-hidden />
          </span>
        }
        footer={
          <Link href="/login" className="font-semibold text-primary hover:underline">
            {t("login.submit")}
          </Link>
        }
      >
        <div role="status" className="space-y-3 text-[15px] leading-relaxed" data-testid="register-check-email">
          <p>{t("register.checkEmailBody", { email: sentTo })}</p>
          <p className="text-sm text-muted-foreground">{t("register.checkEmailHint")}</p>
          {resent ? (
            <p className="text-sm font-medium text-success-strong">{t("register.resent")}</p>
          ) : (
            <Button variant="outline" onClick={resend}>
              {t("register.resend")}
            </Button>
          )}
        </div>
      </AuthCard>
    );
  }

  const message = isApiError(error) ? error.message : error ? tc("genericError") : null;

  return (
    <AuthCard
      title={t("register.title")}
      subtitle={t("register.subtitle")}
      footer={
        <>
          {t("register.haveAccount")}{" "}
          <Link href="/login" className="font-semibold text-primary hover:underline">
            {t("login.submit")}
          </Link>
        </>
      }
    >
      {message ? (
        <Alert variant="destructive" className="mb-5" role="alert">
          <AlertCircle aria-hidden />
          <AlertDescription className="text-foreground">{message}</AlertDescription>
        </Alert>
      ) : null}
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <Field id="display_name" label={t("displayName")} optionalLabel={tc("optional")} error={errors.display_name?.message}>
          <Input id="display_name" autoComplete="name" aria-invalid={Boolean(errors.display_name)} {...register("display_name")} />
        </Field>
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
        <Field id="password" label={t("password")} hint={t("passwordHint")} error={errors.password?.message}>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            aria-invalid={Boolean(errors.password)}
            aria-describedby={describedBy("password", { hint: true, error: Boolean(errors.password) })}
            {...register("password")}
          />
        </Field>

        <fieldset className="space-y-3 rounded-xl border border-border bg-muted/40 p-4">
          <legend className="px-1 text-sm font-semibold">{t("register.consentsTitle")}</legend>
          {CONSENTS.map((c) => {
            const err = errors[c.name]?.message;
            return (
              <div key={c.name} className="space-y-1">
                <div className="flex items-start gap-3">
                  <Controller
                    control={control}
                    name={c.name}
                    render={({ field }) => (
                      <Checkbox
                        id={c.name}
                        checked={field.value}
                        onCheckedChange={(val) => field.onChange(val === true)}
                        onBlur={field.onBlur}
                        ref={field.ref}
                        aria-invalid={Boolean(err)}
                        aria-describedby={err ? `${c.name}-error` : undefined}
                        className="mt-0.5"
                        data-testid={`consent-${c.name}`}
                      />
                    )}
                  />
                  <label htmlFor={c.name} className="cursor-pointer text-sm leading-snug">
                    {t.rich(`register.${c.key}`, {
                      link: (chunks) => (
                        <Link href={c.href} target="_blank" rel="noopener" className="font-medium text-primary underline underline-offset-2">
                          {chunks}
                          <span className="sr-only"> {tc("opensInNewTab")}</span>
                        </Link>
                      ),
                    })}
                  </label>
                </div>
                <FieldMessage id={`${c.name}-error`} className="pl-8">
                  {err}
                </FieldMessage>
              </div>
            );
          })}
        </fieldset>

        <Button type="submit" className="w-full" size="lg" disabled={isSubmitting} data-testid="register-submit">
          {isSubmitting ? t("register.submitting") : t("register.submit")}
        </Button>
      </form>
    </AuthCard>
  );
}
