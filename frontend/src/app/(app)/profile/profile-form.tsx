"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Info } from "lucide-react";
import { describedBy, Field } from "@/components/auth/field";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState, LoadingBlock } from "@/components/common/states";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import type { PregnancyStatus, Profile, Sex } from "@/lib/api/types";
import { useProfile } from "@/lib/hooks/use-session";
import { FamilyMembersSection } from "./family-members-section";

const SEXES = ["female", "male", "intersex", "prefer_not_to_say"] as const;
const PREGNANCY = ["unknown", "pregnant", "not_pregnant", "not_applicable"] as const;

export function ProfileForm() {
  const t = useTranslations("profile");
  const tc = useTranslations("common");
  const queryClient = useQueryClient();
  const { data: profile, isLoading, isError, error, refetch } = useProfile();
  const [saved, setSaved] = useState(false);

  const schema = z.object({
    display_name: z.string().trim().max(120),
    date_of_birth: z
      .string()
      .refine((v) => !v || (/^\d{4}-\d{2}-\d{2}$/.test(v) && new Date(v) <= new Date() && Number(v.slice(0, 4)) >= 1900), t("invalidDob")),
    sex: z.enum(["", ...SEXES]),
    pregnancy_status: z.enum(PREGNANCY),
    known_conditions: z.string().max(1200),
  });
  type Values = z.infer<typeof schema>;

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { display_name: "", date_of_birth: "", sex: "", pregnancy_status: "unknown", known_conditions: "" },
  });

  useEffect(() => {
    if (profile) {
      reset({
        display_name: profile.display_name ?? "",
        date_of_birth: profile.date_of_birth ?? "",
        sex: profile.sex ?? "",
        pregnancy_status: profile.pregnancy_status ?? "unknown",
        known_conditions: profile.known_conditions.join(", "),
      });
    }
  }, [profile, reset]);

  const mutation = useMutation({
    mutationFn: (values: Values) =>
      api.updateProfile({
        display_name: values.display_name || null,
        date_of_birth: values.date_of_birth || null,
        sex: (values.sex || null) as Sex | null,
        pregnancy_status: values.pregnancy_status as PregnancyStatus,
        known_conditions: values.known_conditions
          .split(",")
          .map((c) => c.trim())
          .filter(Boolean)
          .slice(0, 20),
      }),
    onSuccess: (updated: Profile) => {
      queryClient.setQueryData(["profile"], updated);
      setSaved(true);
    },
  });

  if (isLoading) return <LoadingBlock lines={6} />;
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const fieldErrors = isApiError(mutation.error) ? mutation.error.fields : [];
  const serverError = (name: string) => fieldErrors.find((f) => f.field === name)?.message;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <Alert variant="brand">
        <Info aria-hidden />
        <AlertTitle>{t("whyTitle")}</AlertTitle>
        <AlertDescription>{t("whyBody")}</AlertDescription>
      </Alert>
      <Card className="max-w-2xl p-5 sm:p-6">
        <form
          onSubmit={handleSubmit((v) => {
            setSaved(false);
            mutation.mutate(v);
          })}
          noValidate
          className="space-y-5"
        >
          <Field id="email" label={t("email")}>
            <Input id="email" value={profile?.email ?? ""} readOnly disabled />
          </Field>
          <Field id="display_name" label={t("displayName")} optionalLabel={tc("optional")} error={errors.display_name?.message ?? serverError("display_name")}>
            <Input id="display_name" autoComplete="name" {...register("display_name")} />
          </Field>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field id="date_of_birth" label={t("dateOfBirth")} optionalLabel={tc("optional")} error={errors.date_of_birth?.message ?? serverError("date_of_birth")}>
              <Input
                id="date_of_birth"
                type="date"
                max={new Date().toISOString().slice(0, 10)}
                autoComplete="bday"
                aria-invalid={Boolean(errors.date_of_birth)}
                aria-describedby={describedBy("date_of_birth", { error: Boolean(errors.date_of_birth) })}
                {...register("date_of_birth")}
              />
            </Field>
            <Field id="sex" label={t("sex")} optionalLabel={tc("optional")}>
              <NativeSelect id="sex" {...register("sex")}>
                <option value="">{t("sexOptions.unset")}</option>
                {SEXES.map((s) => (
                  <option key={s} value={s}>
                    {t(`sexOptions.${s}`)}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field id="pregnancy_status" label={t("pregnancy")}>
            <NativeSelect id="pregnancy_status" {...register("pregnancy_status")}>
              {PREGNANCY.map((p) => (
                <option key={p} value={p}>
                  {t(`pregnancyOptions.${p}`)}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field id="known_conditions" label={t("conditions")} hint={t("conditionsHelp")} optionalLabel={tc("optional")}>
            <Input id="known_conditions" aria-describedby="known_conditions-hint" {...register("known_conditions")} />
          </Field>

          {mutation.isError && !fieldErrors.length ? <ErrorState error={mutation.error} /> : null}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={mutation.isPending || !isDirty} data-testid="profile-save">
              {mutation.isPending ? tc("saving") : tc("save")}
            </Button>
            {saved && !isDirty ? (
              <p role="status" className="flex items-center gap-1.5 text-sm font-medium text-success-strong">
                <CheckCircle2 className="size-4" aria-hidden />
                {t("saved")}
              </p>
            ) : null}
          </div>
        </form>
      </Card>
      <FamilyMembersSection />
    </div>
  );
}
