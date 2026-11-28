"use client";

import { useTranslations } from "next-intl";
import { CircleCheck, CircleHelp, Siren, Stethoscope, TriangleAlert, type LucideIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { urgencyMeta, type UrgencyMeta } from "@/lib/urgency";
import { cn } from "@/lib/utils";

const ICONS: Record<UrgencyMeta["icon"], LucideIcon> = {
  check: CircleCheck,
  stethoscope: Stethoscope,
  alert: TriangleAlert,
  siren: Siren,
  help: CircleHelp,
};

export function UrgencyIcon({ urgency, className }: { urgency: string | null | undefined; className?: string }) {
  const meta = urgencyMeta(urgency);
  const Icon = meta ? ICONS[meta.icon] : CircleHelp;
  return <Icon className={className} aria-hidden />;
}

/** Icon + text label (+ optional state number). Colour is never the only signal. */
export function UrgencyBadge({
  urgency,
  showState = false,
  className,
  size = "default",
}: {
  urgency: string | null | undefined;
  showState?: boolean;
  className?: string;
  size?: "default" | "lg";
}) {
  const t = useTranslations("urgency");
  const meta = urgencyMeta(urgency);
  if (!meta) {
    return (
      <Badge variant="muted" className={className} data-urgency="none">
        <CircleHelp aria-hidden />
        {t("unknown")}
      </Badge>
    );
  }
  const Icon = ICONS[meta.icon];
  return (
    <Badge
      variant={meta.tone}
      className={cn(showState && "max-w-full whitespace-normal", size === "lg" && "px-3 py-1 text-sm [&_svg]:size-4", className)}
      data-urgency={meta.urgency}
      data-testid="urgency-badge"
    >
      <Icon aria-hidden />
      <span>{t(`labels.${meta.labelKey}`)}</span>
      {showState ? <span className="font-normal opacity-80">· {t("state", { state: meta.state })}</span> : null}
    </Badge>
  );
}
