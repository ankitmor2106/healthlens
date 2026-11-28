"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { MapPin, Phone, Siren, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { SafetyAssessment, Urgency } from "@/lib/api/types";
import { cn } from "@/lib/utils";

interface Props {
  urgency: Urgency | string | null | undefined;
  safety?: Partial<SafetyAssessment> | null;
  emergencyNumber?: string;
  reportId?: string;
  preliminary?: boolean;
  className?: string;
}

/**
 * Unmissable banner for urgent / possible-emergency states. role="alert" so screen readers
 * announce it immediately; large tel: button; never relies on colour alone.
 */
export function EmergencyBanner({ urgency, safety, emergencyNumber = "112", reportId, preliminary, className }: Props) {
  const t = useTranslations("emergency");
  const tu = useTranslations("urgency");
  if (urgency !== "potential_emergency" && urgency !== "urgent_review") return null;
  const emergency = urgency === "potential_emergency";
  const careType = emergency ? "emergency" : "urgent_care";
  const careHref = `/find-care?type=${careType}${reportId ? `&report=${encodeURIComponent(reportId)}` : ""}`;
  const instructions = safety?.emergency_instructions?.length
    ? safety.emergency_instructions
    : [emergency ? t("fallbackInstructions", { number: emergencyNumber }) : t("urgentFallback", { number: emergencyNumber })];
  const Icon = emergency ? Siren : TriangleAlert;

  return (
    <section
      role="alert"
      aria-labelledby="emergency-banner-title"
      data-testid="emergency-banner"
      data-urgency={urgency}
      className={cn(
        "overflow-hidden rounded-2xl border-2 shadow-card",
        emergency ? "border-[#991b1b] bg-[#b91c1c] text-white" : "border-urgent bg-urgent-soft text-foreground",
        className,
      )}
    >
      <div className="p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span
            className={cn(
              "flex size-11 shrink-0 items-center justify-center rounded-full",
              emergency ? "bg-white/15 text-white" : "bg-urgent/15 text-urgent-strong",
            )}
          >
            <Icon className="size-6" aria-hidden />
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <p className={cn("text-xs font-semibold uppercase tracking-wide", emergency ? "text-white/90" : "text-urgent-strong")}>
              {tu(emergency ? "labels.emergency" : "labels.urgent")} · {tu("state", { state: emergency ? 4 : 3 })}
            </p>
            <h2 id="emergency-banner-title" className="text-xl font-bold leading-snug sm:text-2xl">
              {safety?.headline || t(emergency ? "title" : "urgentTitle")}
            </h2>
            {safety?.recommended_action ? (
              <p className={cn("text-[15px] leading-relaxed", emergency ? "text-white" : "text-foreground")}>{safety.recommended_action}</p>
            ) : null}
            {preliminary ? <p className={cn("text-sm", emergency ? "text-white/90" : "text-muted-foreground")}>{t("preliminary")}</p> : null}
          </div>
        </div>

        <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <Button
            asChild
            size="xl"
            variant={emergency ? "emergency" : "destructive"}
            className="h-auto min-h-14 w-full whitespace-normal py-3 text-center text-lg font-bold sm:w-auto"
          >
            <a href={`tel:${emergencyNumber}`} data-testid="call-emergency">
              <Phone className="size-5" aria-hidden />
              {t("call", { number: emergencyNumber })}
            </a>
          </Button>
          <Button
            asChild
            size="xl"
            variant="outline"
            className={cn(
              "h-auto min-h-14 w-full whitespace-normal py-3 text-center sm:w-auto",
              emergency && "border-white/70 bg-transparent text-white hover:bg-white/10 dark:border-white/70 dark:bg-transparent",
            )}
          >
            <Link href={careHref} data-testid="find-care-from-banner">
              <MapPin className="size-5" aria-hidden />
              {emergency ? t("findEmergency") : t("findUrgent")}
            </Link>
          </Button>
        </div>

        <div className={cn("mt-5 rounded-xl p-4", emergency ? "bg-black/15" : "bg-card/70")}>
          <h3 className="text-sm font-semibold">{t("instructionsTitle")}</h3>
          <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-[15px] leading-relaxed">
            {instructions.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
