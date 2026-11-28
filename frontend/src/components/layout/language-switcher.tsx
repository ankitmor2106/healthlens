"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { Check, Languages } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { api } from "@/lib/api/endpoints";
import { hasSessionHint } from "@/lib/hooks/use-session";
import { setLocaleCookie } from "@/lib/preferences";
import { locales, type AppLocale } from "@/i18n/config";
import { cn } from "@/lib/utils";

/** Persists the choice in the NEXT_LOCALE cookie and, when signed in, in the profile. */
export async function changeLocale(next: AppLocale, opts: { signedIn: boolean }): Promise<void> {
  setLocaleCookie(next);
  if (opts.signedIn) {
    try {
      await api.updateProfile({ language: next }, { redirectOnAuthFailure: false });
    } catch {
      // The cookie is enough for the interface; the profile will sync on next sign-in.
    }
  }
}

export function LanguageSwitcher({ className }: { className?: string }) {
  const t = useTranslations("language");
  const locale = useLocale();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [pending, startTransition] = useTransition();
  const [announcement, setAnnouncement] = useState("");

  async function select(next: AppLocale) {
    if (next === locale) return;
    await changeLocale(next, { signedIn: hasSessionHint() });
    await queryClient.invalidateQueries({ queryKey: ["profile"] });
    setAnnouncement(t("changed", { language: t(next) }));
    startTransition(() => router.refresh());
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="sm"
            className={cn("h-11 min-w-11 gap-1.5 px-2.5 text-muted-foreground hover:text-foreground sm:px-3", className)}
            aria-label={`${t("label")}: ${t(locale)}`}
            data-testid="language-switcher"
            disabled={pending}
          >
            <Languages className="size-[18px]" aria-hidden />
            <span className="hidden text-sm font-medium sm:inline">{t(locale)}</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuLabel>{t("label")}</DropdownMenuLabel>
          {locales.map((l) => (
            <DropdownMenuItem key={l} onSelect={() => void select(l)} lang={l} data-testid={`language-option-${l}`}>
              <span className="flex-1">{t(l)}</span>
              {l === locale ? <Check className="size-4 text-primary" aria-hidden /> : null}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <span className="sr-only" aria-live="polite">
        {announcement}
      </span>
    </>
  );
}
