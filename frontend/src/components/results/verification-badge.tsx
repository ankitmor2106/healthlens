"use client";

import { useTranslations } from "next-intl";
import { Ban, BadgeCheck, Calculator, CircleAlert, GitCompareArrows, UserCheck, type LucideIcon } from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/badge";

type Known = "verified" | "user_confirmed" | "unverified" | "conflict" | "excluded";

const META: Record<Known, { icon: LucideIcon; variant: NonNullable<BadgeProps["variant"]> }> = {
  verified: { icon: BadgeCheck, variant: "success" },
  user_confirmed: { icon: UserCheck, variant: "info" },
  unverified: { icon: CircleAlert, variant: "warning" },
  conflict: { icon: GitCompareArrows, variant: "urgent" },
  excluded: { icon: Ban, variant: "muted" },
};

function isKnown(s: string): s is Known {
  return s in META;
}

/** Verification status of an extracted value: icon + label, with a description for AT. */
export function VerificationBadge({ status, className }: { status: string; className?: string }) {
  const t = useTranslations("verification");
  const key: Known = isKnown(status) ? status : "unverified";
  const { icon: Icon, variant } = META[key];
  return (
    <Badge variant={variant} className={className} title={t(`descriptions.${key}`)} data-testid="verification-badge" data-status={key}>
      <Icon aria-hidden />
      {t(key)}
      <span className="sr-only">: {t(`descriptions.${key}`)}</span>
    </Badge>
  );
}

export function CalculatedBadge({ className }: { className?: string }) {
  const t = useTranslations("verification");
  return (
    <Badge variant="outline" className={className} title={t("descriptions.calculated")}>
      <Calculator aria-hidden />
      {t("calculated")}
    </Badge>
  );
}
