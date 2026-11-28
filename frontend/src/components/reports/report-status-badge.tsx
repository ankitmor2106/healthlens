"use client";

import { useTranslations } from "next-intl";
import { CheckCircle2, CircleDashed, FileUp, Loader2, MessageSquareWarning, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";

const META = {
  uploaded: { icon: FileUp, variant: "muted" },
  processing: { icon: Loader2, variant: "info" },
  requires_clarification: { icon: MessageSquareWarning, variant: "warning" },
  analyzed: { icon: CheckCircle2, variant: "success" },
  failed: { icon: XCircle, variant: "emergency" },
} as const;

type Known = keyof typeof META;

export function ReportStatusBadge({ status }: { status: string }) {
  const t = useTranslations("history.statuses");
  if (!(status in META)) {
    return (
      <Badge variant="muted">
        <CircleDashed aria-hidden />
        {status}
      </Badge>
    );
  }
  const key = status as Known;
  const { icon: Icon, variant } = META[key];
  return (
    <Badge variant={variant} data-testid="report-status" data-status={key}>
      <Icon aria-hidden className={key === "processing" ? "animate-spin" : undefined} />
      {t(key)}
    </Badge>
  );
}
