"use client";

import { useState, useTransition } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Languages, Monitor, Moon, ShieldCheck, Sun, Zap } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { changeLocale } from "@/components/layout/language-switcher";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api/endpoints";
import type { ThemePreference } from "@/lib/api/types";
import { useProfile } from "@/lib/hooks/use-session";
import { applyReducedMotion, applyTheme } from "@/lib/preferences";
import { locales, type AppLocale } from "@/i18n/config";

const THEMES: { value: ThemePreference; icon: typeof Sun }[] = [
  { value: "system", icon: Monitor },
  { value: "light", icon: Sun },
  { value: "dark", icon: Moon },
];

export function SettingsView() {
  const t = useTranslations("settings");
  const tl = useTranslations("language");
  const tt = useTranslations("theme");
  const locale = useLocale();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: profile } = useProfile();
  const [, startTransition] = useTransition();
  const [status, setStatus] = useState("");
  const [themeOverride, setThemeOverride] = useState<ThemePreference | null>(null);
  const [motionOverride, setMotionOverride] = useState<boolean | null>(null);
  const theme = themeOverride ?? profile?.theme ?? "system";
  const reducedMotion = motionOverride ?? profile?.reduced_motion ?? false;

  async function save(patch: Parameters<typeof api.updateProfile>[0]) {
    try {
      const updated = await api.updateProfile(patch);
      queryClient.setQueryData(["profile"], updated);
      setStatus(t("saved"));
    } catch {
      setStatus("");
    }
  }

  async function onLanguage(next: AppLocale) {
    await changeLocale(next, { signedIn: true });
    await queryClient.invalidateQueries({ queryKey: ["profile"] });
    setStatus(tl("changed", { language: tl(next) }));
    startTransition(() => router.refresh());
  }

  function onTheme(next: ThemePreference) {
    setThemeOverride(next);
    applyTheme(next);
    void save({ theme: next });
  }

  function onMotion(next: boolean) {
    setMotionOverride(next);
    applyReducedMotion(next);
    void save({ reduced_motion: next }).then(() => startTransition(() => router.refresh()));
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <p className="sr-only" aria-live="polite">
        {status}
      </p>

      <Card className="p-5 sm:p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Languages className="size-5 text-primary" aria-hidden />
          {t("languageTitle")}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{t("languageBody")}</p>
        <RadioGroup value={locale} onValueChange={(v) => void onLanguage(v as AppLocale)} className="mt-4 gap-2 sm:grid-cols-2" aria-label={t("languageTitle")}>
          {locales.map((l) => (
            <div key={l} className="flex min-h-12 items-center gap-3 rounded-xl border border-border px-3.5 has-[button[data-state=checked]]:border-brand has-[button[data-state=checked]]:bg-primary-soft">
              <RadioGroupItem value={l} id={`lang-${l}`} data-testid={`settings-language-${l}`} />
              <Label htmlFor={`lang-${l}`} className="flex-1 cursor-pointer" lang={l}>
                {tl(l)}
              </Label>
            </div>
          ))}
        </RadioGroup>
      </Card>

      <Card className="p-5 sm:p-6">
        <h2 className="text-base font-semibold">{t("appearanceTitle")}</h2>
        <fieldset className="mt-4">
          <legend className="text-sm font-medium">{t("themeLegend")}</legend>
          <RadioGroup value={theme} onValueChange={(v) => onTheme(v as ThemePreference)} className="mt-2 gap-2 sm:grid-cols-3">
            {THEMES.map(({ value, icon: Icon }) => (
              <div key={value} className="flex min-h-12 items-center gap-3 rounded-xl border border-border px-3.5 has-[button[data-state=checked]]:border-brand has-[button[data-state=checked]]:bg-primary-soft">
                <RadioGroupItem value={value} id={`theme-${value}`} data-testid={`theme-${value}`} />
                <Label htmlFor={`theme-${value}`} className="flex flex-1 cursor-pointer items-center gap-2">
                  <Icon className="size-4 text-muted-foreground" aria-hidden />
                  {tt(value)}
                </Label>
              </div>
            ))}
          </RadioGroup>
        </fieldset>

        <div className="mt-6 flex items-start justify-between gap-4 border-t border-border pt-5">
          <div>
            <Label htmlFor="reduced-motion" className="flex items-center gap-2 text-base font-semibold">
              <Zap className="size-4 text-primary" aria-hidden />
              {t("motionTitle")}
            </Label>
            <p id="reduced-motion-desc" className="mt-1 text-sm text-muted-foreground">
              {t("motionBody")}
            </p>
          </div>
          <Switch id="reduced-motion" checked={reducedMotion} onCheckedChange={onMotion} aria-describedby="reduced-motion-desc" data-testid="reduced-motion" />
        </div>
      </Card>

      <Link href="/settings/privacy" className="flex items-center gap-4 rounded-2xl border border-border bg-card p-5 shadow-card transition-colors hover:bg-muted">
        <ShieldCheck className="size-6 shrink-0 text-primary" aria-hidden />
        <span className="flex-1">
          <span className="block font-semibold">{t("privacyLink")}</span>
          <span className="block text-sm text-muted-foreground">{t("privacyLinkBody")}</span>
        </span>
        <ChevronRight className="size-5 text-muted-foreground" aria-hidden />
      </Link>
    </div>
  );
}
