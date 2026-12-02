"use client";

import { useTranslations } from "next-intl";
import { Card } from "@/components/ui/card";
import type { SafetyAssessment } from "@/lib/api/types";
import { urgencyMeta } from "@/lib/urgency";
import { cn } from "@/lib/utils";
import { UrgencyBadge, UrgencyIcon } from "./urgency-badge";

const TONE_RING: Record<string, string> = {
  success: "border-l-success",
  warning: "border-l-warning",
  urgent: "border-l-urgent",
  emergency: "border-l-emergency",
  neutral: "border-l-neutral-status",
};
const TONE_ICON: Record<string, string> = {
  success: "bg-success-soft text-success-strong",
  warning: "bg-warning-soft text-warning-strong",
  urgent: "bg-urgent-soft text-urgent-strong",
  emergency: "bg-emergency-soft text-emergency-strong",
  neutral: "bg-neutral-status-soft text-neutral-status",
};

/** Calm summary of the urgency state, headline and the reasons behind it. */
export function UrgencySummary({
  safety,
  reportType,
  className,
}: {
  safety: SafetyAssessment;
  reportType?: string | null;
  className?: string;
}) {
  const t = useTranslations("urgency");
  const meta = urgencyMeta(safety.urgency);
  const tone = meta?.tone ?? "neutral";
  const unsupported =
    (safety.reasons?.some((r) => r.rule_id === "coverage.unsupported") ?? false) ||
    reportType === "unsupported" ||
    reportType === "unknown";
  const headline =
    safety.urgency === "unable_to_assess"
      ? unsupported
        ? t("unsupportedHeadline")
        : t("unavailableHeadline")
      : safety.headline;
  return (
    <Card className={cn("border-l-4 p-5 sm:p-6", TONE_RING[tone], className)} data-testid="urgency-summary">
      <div className="flex items-start gap-4">
        <span className={cn("hidden size-12 shrink-0 items-center justify-center rounded-full sm:flex", TONE_ICON[tone])}>
          <UrgencyIcon urgency={safety.urgency} className="size-6" />
        </span>
        <div className="min-w-0 flex-1 space-y-2">
          <UrgencyBadge urgency={safety.urgency} showState size="lg" />
          <p className="text-lg font-semibold leading-snug">{headline}</p>
          {safety.reasons?.length ? (
            <div>
              <h3 className="text-sm font-medium text-muted-foreground">{t("whyTitle")}</h3>
              <ul className="mt-1.5 space-y-1.5 text-[15px] leading-relaxed">
                {safety.reasons.map((r, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="mt-2 size-1.5 shrink-0 rounded-full bg-muted-foreground/60" aria-hidden />
                    <span>
                      {r.rule_id === "coverage.unsupported" ? t("unsupportedReason") : r.message}
                      {r.value_display ? <span className="ml-1 font-semibold">({r.value_display})</span> : null}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {safety.ruleset_version ? (
            <p className="text-xs text-muted-foreground">{t("rulesNote", { version: safety.ruleset_version })}</p>
          ) : null}
        </div>
      </div>
    </Card>
  );
}
