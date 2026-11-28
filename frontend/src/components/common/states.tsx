"use client";

import { useTranslations } from "next-intl";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { isApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
  className,
}: {
  icon?: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  title: React.ReactNode;
  description?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-2xl border border-dashed border-border bg-card px-6 py-12 text-center", className)}>
      <span className="mb-4 flex size-12 items-center justify-center rounded-full bg-primary-soft text-primary">
        <Icon className="size-6" aria-hidden />
      </span>
      <h2 className="text-base font-semibold">{title}</h2>
      {description ? <p className="mt-1.5 max-w-md text-sm text-muted-foreground">{description}</p> : null}
      {action ? <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

/** Shows the backend's user-safe message (or a generic one) with an optional retry. */
export function ErrorState({
  error,
  title,
  onRetry,
  className,
}: {
  error: unknown;
  title?: React.ReactNode;
  onRetry?: () => void;
  className?: string;
}) {
  const t = useTranslations("common");
  const te = useTranslations("errors");
  let message = t("genericError");
  let ref: string | null = null;
  if (isApiError(error)) {
    if (error.code === "network_error") message = t("networkError");
    else if (error.code === "rate_limited") message = te("rateLimited");
    else if (error.code === "csrf_failed") message = te("csrf");
    else message = error.message || message;
    ref = error.correlationId;
  }
  return (
    <Alert variant="destructive" className={className} role="alert">
      <AlertCircle aria-hidden />
      <AlertTitle>{title ?? te("title")}</AlertTitle>
      <AlertDescription>
        <p>{message}</p>
        {ref ? <p className="mt-1 text-xs">{t("correlationId", { id: ref })}</p> : null}
        {onRetry ? (
          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
            <RefreshCw aria-hidden />
            {t("retry")}
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}

export function LoadingBlock({ lines = 3, className, label }: { lines?: number; className?: string; label?: string }) {
  const t = useTranslations("common");
  return (
    <div className={cn("space-y-3", className)} role="status" aria-live="polite">
      <span className="sr-only">{label ?? t("loading")}</span>
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={cn("h-5", i === 0 ? "w-2/3" : i % 2 ? "w-full" : "w-5/6")} />
      ))}
    </div>
  );
}

export function CardSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn("rounded-2xl border border-border bg-card p-5 shadow-card", className)} aria-hidden>
      <Skeleton className="h-5 w-1/2" />
      <Skeleton className="mt-3 h-4 w-full" />
      <Skeleton className="mt-2 h-4 w-4/5" />
    </div>
  );
}
