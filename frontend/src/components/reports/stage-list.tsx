"use client";

import { useTranslations } from "next-intl";
import { CheckCircle2, Circle, Loader2, PauseCircle, XCircle } from "lucide-react";
import type { JobStage } from "@/lib/api/types";
import { collapseStages, isKnownStageLabel, type DisplayStageStatus } from "@/lib/stages";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

const ICON: Record<DisplayStageStatus, { icon: typeof Circle; cls: string }> = {
  done: { icon: CheckCircle2, cls: "text-success-strong" },
  running: { icon: Loader2, cls: "animate-spin text-primary" },
  pending: { icon: Circle, cls: "text-muted-foreground/60" },
  failed: { icon: XCircle, cls: "text-emergency-strong" },
  paused: { icon: PauseCircle, cls: "text-warning-strong" },
};

/** Real job stages (no invented percentages), de-duplicated by label, in backend order. */
export function StageList({ stages, jobStatus, currentStage }: { stages: JobStage[]; jobStatus: string; currentStage?: string }) {
  const t = useTranslations("stages");
  const tp = useTranslations("processing");
  const items = collapseStages(stages, jobStatus, currentStage);
  return (
    <ol className="space-y-1" data-testid="stage-list">
      {items.map((s) => {
        const { icon: Icon, cls } = ICON[s.status];
        const label = isKnownStageLabel(s.label) ? t(s.label) : t("unknown");
        const duration = s.status === "done" ? formatDuration(s.durationMs) : null;
        return (
          <li
            key={s.label}
            className={cn(
              "flex min-h-12 items-center gap-3 rounded-xl px-3 py-2",
              s.status === "running" && "bg-primary-soft",
              s.status === "failed" && "bg-emergency-soft",
              s.status === "paused" && "bg-warning-soft",
            )}
            data-stage={s.label}
            data-status={s.status}
            aria-current={s.status === "running" ? "step" : undefined}
          >
            <Icon className={cn("size-5 shrink-0", cls)} aria-hidden />
            <span className={cn("flex-1 text-[15px]", s.status === "pending" ? "text-muted-foreground" : "font-medium")}>{label}</span>
            <span className="text-xs text-muted-foreground">
              {tp(`status.${s.status}`)}
              {duration ? <span className="hidden sm:inline"> · {tp("duration", { duration })}</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
