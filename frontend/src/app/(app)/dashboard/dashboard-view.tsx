"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileText, LineChart, Loader2, MessageSquareWarning, ShieldCheck, Stethoscope, UploadCloud } from "lucide-react";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/common/states";
import { ReportStatusBadge } from "@/components/reports/report-status-badge";
import { reportHref } from "@/components/reports/report-links";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/endpoints";
import type { Report } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useProfile } from "@/lib/hooks/use-session";
import { urgencyMeta } from "@/lib/urgency";

const FOLLOW_UP_URGENCIES = new Set(["potential_emergency", "urgent_review", "non_emergency_review", "unable_to_assess"]);
const PENDING = new Set(["uploaded", "processing", "requires_clarification"]);

function ReportRow({ r }: { r: Report }) {
  const t = useTranslations("history");
  const locale = useLocale();
  return (
    <li>
      <Link
        href={reportHref(r)}
        className="flex flex-col gap-2 rounded-xl px-3 py-3 transition-colors hover:bg-muted sm:flex-row sm:items-center sm:gap-4"
        data-testid="dashboard-report"
      >
        <span className="flex min-w-0 flex-1 items-center gap-3">
          <FileText className="size-5 shrink-0 text-primary" aria-hidden />
          <span className="min-w-0">
            <span className="block truncate font-medium">{r.display_name}</span>
            <span className="block text-xs text-muted-foreground">{t("uploaded", { date: formatDate(r.created_at, locale) })}</span>
              {r.family_member_name ? <span className="mt-0.5 block text-xs font-medium text-primary">{t("forMember", { name: r.family_member_name })}</span> : null}
          </span>
        </span>
        <span className="flex flex-wrap gap-2 pl-8 sm:pl-0">
          {r.status !== "analyzed" ? <ReportStatusBadge status={r.status} /> : null}
          {r.urgency_level ? <UrgencyBadge urgency={r.urgency_level} /> : null}
        </span>
      </Link>
    </li>
  );
}

export function DashboardView() {
  const t = useTranslations("dashboard");
  const th = useTranslations("history");
  const tu = useTranslations("urgency");
  const { data: profile } = useProfile();
  const reportsQuery = useQuery({
    queryKey: ["reports", { dashboard: true }],
    queryFn: () => api.reports({ page: 1, page_size: 20, sort: "created_desc" }),
    refetchInterval: (q) => (q.state.data?.items.some((r) => r.status === "processing" || r.status === "uploaded") ? 4000 : false),
  });
  const trendsQuery = useQuery({ queryKey: ["trends"], queryFn: () => api.trends() });

  const reports = reportsQuery.data?.items ?? [];
  const recent = reports.slice(0, 5);
  const pending = reports.filter((r) => PENDING.has(r.status));
  const followUps = reports.filter((r) => r.status === "analyzed" && r.urgency_level && FOLLOW_UP_URGENCIES.has(r.urgency_level)).slice(0, 4);
  const series = trendsQuery.data?.series ?? [];

  return (
    <div className="space-y-6">
      <div className="space-y-1.5">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          {profile?.display_name ? t("welcome", { name: profile.display_name }) : t("welcomeNoName")}
        </h1>
        <p className="text-[15px] text-muted-foreground">{t("subtitle")}</p>
      </div>

      <Card className="overflow-hidden border-brand/25 bg-primary-soft">
        <div className="flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8">
          <div className="flex items-start gap-4">
            <span className="hidden size-12 shrink-0 items-center justify-center rounded-2xl bg-card text-primary shadow-soft sm:flex">
              <UploadCloud className="size-6" aria-hidden />
            </span>
            <div>
              <h2 className="text-xl font-semibold">{t("uploadCardTitle")}</h2>
              <p className="mt-1 max-w-lg text-sm text-foreground/80">{t("uploadCardBody")}</p>
            </div>
          </div>
          <Button asChild size="lg" className="w-full sm:w-auto" data-testid="dashboard-upload">
            <Link href="/upload">
              <UploadCloud aria-hidden />
              {t("uploadCta")}
            </Link>
          </Button>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
            <CardTitle>{t("recentTitle")}</CardTitle>
            {reports.length ? (
              <Button asChild variant="link" size="sm">
                <Link href="/reports">
                  {t("viewAll")}
                  <ArrowRight aria-hidden />
                </Link>
              </Button>
            ) : null}
          </CardHeader>
          <CardContent>
            {reportsQuery.isLoading ? (
              <CardSkeleton className="border-0 shadow-none" />
            ) : reportsQuery.isError ? (
              <ErrorState error={reportsQuery.error} onRetry={() => void reportsQuery.refetch()} />
            ) : recent.length === 0 ? (
              <EmptyState icon={FileText} title={t("emptyTitle")} description={t("emptyBody")} className="border-0 py-8" />
            ) : (
              <ul className="-mx-3 divide-y divide-border">
                {recent.map((r) => (
                  <ReportRow key={r.id} r={r} />
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("pendingTitle")}</CardTitle>
          </CardHeader>
          <CardContent>
            {pending.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("pendingEmpty")}</p>
            ) : (
              <ul className="space-y-2">
                {pending.map((r) => (
                  <li key={r.id}>
                    <Link href={`/reports/${r.id}/processing`} className="flex items-center gap-3 rounded-xl border border-border p-3 hover:bg-muted">
                      {r.status === "requires_clarification" ? (
                        <MessageSquareWarning className="size-5 shrink-0 text-warning-strong" aria-hidden />
                      ) : (
                        <Loader2 className="size-5 shrink-0 animate-spin text-primary" aria-hidden />
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium">{r.display_name}</span>
                        {r.family_member_name ? <span className="block truncate text-xs text-primary">{th("forMember", { name: r.family_member_name })}</span> : null}
                        <span className="block text-xs text-muted-foreground">
                          {r.status === "requires_clarification" ? t("needsAttention") : <ReportStatusBadge status={r.status} />}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Stethoscope className="size-5 text-primary" aria-hidden />
              {t("followUpTitle")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {followUps.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("followUpEmpty")}</p>
            ) : (
              <ul className="space-y-2">
                {followUps.map((r) => {
                  const meta = urgencyMeta(r.urgency_level);
                  return (
                    <li key={r.id}>
                      <Link href={`/reports/${r.id}`} className="block rounded-xl border border-border p-3 hover:bg-muted">
                        <UrgencyBadge urgency={r.urgency_level} />
                        <span className="mt-1.5 block truncate text-sm" title={r.display_name}>
                          {r.display_name}
                        </span>
                        {r.family_member_name ? <span className="mt-0.5 block truncate text-xs text-primary">{th("forMember", { name: r.family_member_name })}</span> : null}
                        <span className="sr-only">{meta ? tu(`labels.${meta.labelKey}`) : ""}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <LineChart className="size-5 text-primary" aria-hidden />
              {t("trendsTitle")}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {series.length ? (
              <>
                <p className="text-sm text-muted-foreground">{t("trendsSeriesCount", { count: series.length })}</p>
                <ul className="space-y-1.5 text-sm">
                  {series.slice(0, 4).map((s) => {
                    const last = s.points[s.points.length - 1];
                    return (
                      <li key={`${s.analyte_code}-${s.unit}`} className="flex justify-between gap-3">
                        <span className="truncate">{s.name}</span>
                        <span className="shrink-0 tabular-nums text-muted-foreground">
                          {last?.value} {s.unit}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">{trendsQuery.isLoading ? "…" : t("trendsEmpty")}</p>
            )}
            <Button asChild variant="outline" size="sm">
              <Link href="/trends">{t("trendsCta")}</Link>
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="size-5 text-primary" aria-hidden />
              {t("privacyTitle")}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-sm text-muted-foreground">{t("privacyBody")}</p>
            <Button asChild variant="outline" size="sm">
              <Link href="/settings/privacy">{t("privacyCta")}</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
