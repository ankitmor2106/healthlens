"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, FileText, Filter, RotateCcw, Search, Trash2, Upload, X } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/common/states";
import { ReportStatusBadge } from "@/components/reports/report-status-badge";
import { reportHref } from "@/components/reports/report-links";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { api } from "@/lib/api/endpoints";
import type { Report, ReportSort } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useDebounced } from "@/lib/hooks/use-debounced";

const PAGE_SIZE = 10;
const TYPES = ["cbc", "lipid", "glucose", "lft", "kft", "thyroid", "mixed", "unsupported"] as const;
const STATUSES = ["uploaded", "processing", "requires_clarification", "analyzed", "failed"] as const;
const SORTS: ReportSort[] = ["created_desc", "created_asc", "report_date_desc"];
type KnownType = (typeof TYPES)[number] | "unknown";

function typeKey(t: string | null): KnownType {
  return (TYPES as readonly string[]).includes(t ?? "") ? (t as KnownType) : "unknown";
}

export function ReportsHistory() {
  const t = useTranslations("history");
  const tf = useTranslations("profile.family");
  const tc = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const ids = useId();

  const [q, setQ] = useState(params.get("q") ?? "");
  const debouncedQ = useDebounced(q.trim(), 350);
  const reportType = params.get("type") ?? "";
  const status = params.get("status") ?? "";
  const dateFrom = params.get("from") ?? "";
  const dateTo = params.get("to") ?? "";
  const memberId = params.get("member") ?? "";
  const isSelfFilter = memberId === "self";
  const sortParam = params.get("sort") as ReportSort | null;
  const sort: ReportSort = sortParam && SORTS.includes(sortParam) ? sortParam : "created_desc";
  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const [showFilters, setShowFilters] = useState(Boolean(reportType || status || dateFrom || dateTo));
  const [toDelete, setToDelete] = useState<Report | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const familyMembersQuery = useQuery({
    queryKey: ["familyMembers", true],
    queryFn: () => api.familyMembers(true),
  });

  function updateParams(patch: Record<string, string | null>, resetPage = true) {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (resetPage && !("page" in patch)) next.delete("page");
    const qs = next.toString();
    // Native history updates integrate with useSearchParams without a server round trip.
    window.history.replaceState(null, "", qs ? `${pathname}?${qs}` : pathname);
  }

  const effectiveQ = debouncedQ;
  const query = useQuery({
    queryKey: ["reports", { q: effectiveQ, reportType, status, dateFrom, dateTo, memberId, sort, page }],
    queryFn: () =>
      api.reports({
        q: effectiveQ || undefined,
        report_type: reportType || undefined,
        status: status || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        family_member_id: memberId && !isSelfFilter ? memberId : undefined,
        subject_is_account_holder: isSelfFilter ? true : undefined,
        sort,
        page,
        page_size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
    refetchInterval: (qq) =>
      qq.state.data?.items.some((r) => r.status === "processing" || r.status === "uploaded") ? 4000 : false,
  });

  const del = useMutation({
    mutationFn: (id: string) => api.deleteReport(id),
    onSuccess: () => {
      setAnnouncement(t("deleted"));
      setToDelete(null);
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
      void queryClient.invalidateQueries({ queryKey: ["trends"] });
    },
  });

  const retry = useMutation({
    mutationFn: async (r: Report) => (r.latest_job ? api.retryJob(r.latest_job.id) : api.reanalyze(r.id)),
    onSuccess: (_job, r) => {
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
      router.push(`/reports/${r.id}/processing`);
    },
  });

  const data = query.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const hasFilters = Boolean(effectiveQ || reportType || status || dateFrom || dateTo || memberId);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        actions={
          <Button asChild>
            <Link href="/upload">
              <Upload aria-hidden />
              {tc("uploadReport")}
            </Link>
          </Button>
        }
      />
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>

      {familyMembersQuery.data?.length ? (
        <div className="flex flex-col gap-2 rounded-2xl border border-border bg-card p-4 shadow-soft sm:flex-row sm:items-center sm:justify-between">
          <Label htmlFor="family-report-filter" className="text-sm font-medium">{t("familyFilterLabel")}</Label>
          <NativeSelect
            id="family-report-filter"
            value={memberId}
            onChange={(e) => updateParams({ member: e.target.value || null })}
            className="w-full sm:max-w-sm"
            data-testid="family-report-filter"
          >
            <option value="">{t("allFamilyReports")}</option>
            <option value="self">{t("myReports")}</option>
            {familyMembersQuery.data.map((member) => (
              <option key={member.id} value={member.id}>
                {member.display_name}{member.is_archived ? ` · ${tf("archivedBadge")}` : ""}
              </option>
            ))}
          </NativeSelect>
        </div>
      ) : null}

      <search className="block space-y-3 rounded-2xl border border-border bg-card p-4 shadow-soft">
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Label htmlFor={`${ids}-q`} className="sr-only">
              {t("searchLabel")}
            </Label>
            <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <Input
              id={`${ids}-q`}
              type="search"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                updateParams({ q: e.target.value.trim() || null });
              }}
              placeholder={t("searchPlaceholder")}
              className="pl-10"
              data-testid="reports-search"
            />
          </div>
          <div className="flex gap-2">
            <div className="min-w-0 flex-1 sm:w-56">
              <Label htmlFor={`${ids}-sort`} className="sr-only">
                {t("sortLabel")}
              </Label>
              <NativeSelect id={`${ids}-sort`} value={sort} onChange={(e) => updateParams({ sort: e.target.value })}>
                {SORTS.map((s) => (
                  <option key={s} value={s}>
                    {t(`sort.${s}`)}
                  </option>
                ))}
              </NativeSelect>
            </div>
            <Button variant="outline" onClick={() => setShowFilters((v) => !v)} aria-expanded={showFilters} aria-controls={`${ids}-filters`}>
              <Filter aria-hidden />
              <span className="hidden sm:inline">{t("filters")}</span>
              <span className="sr-only sm:hidden">{t("filters")}</span>
            </Button>
          </div>
        </div>
        <div id={`${ids}-filters`} hidden={!showFilters} className="grid gap-3 border-t border-border pt-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1.5">
            <Label htmlFor={`${ids}-type`}>{t("typeLabel")}</Label>
            <NativeSelect id={`${ids}-type`} value={reportType} onChange={(e) => updateParams({ type: e.target.value || null })}>
              <option value="">{tc("all")}</option>
              {TYPES.map((ty) => (
                <option key={ty} value={ty}>
                  {t(`types.${ty}`)}
                </option>
              ))}
            </NativeSelect>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${ids}-status`}>{t("statusLabel")}</Label>
            <NativeSelect id={`${ids}-status`} value={status} onChange={(e) => updateParams({ status: e.target.value || null })}>
              <option value="">{tc("all")}</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`statuses.${s}`)}
                </option>
              ))}
            </NativeSelect>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${ids}-from`}>{t("fromLabel")}</Label>
            <Input id={`${ids}-from`} type="date" value={dateFrom} max={dateTo || undefined} onChange={(e) => updateParams({ from: e.target.value || null })} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${ids}-to`}>{t("toLabel")}</Label>
            <Input id={`${ids}-to`} type="date" value={dateTo} min={dateFrom || undefined} onChange={(e) => updateParams({ to: e.target.value || null })} />
          </div>
          {hasFilters ? (
            <div className="sm:col-span-2 lg:col-span-4">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setQ("");
                  window.history.replaceState(null, "", pathname);
                }}
              >
                <X aria-hidden />
                {t("clearFilters")}
              </Button>
            </div>
          ) : null}
        </div>
      </search>

      {query.isLoading ? (
        <div className="space-y-3">
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
        </div>
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : data && data.items.length === 0 ? (
        hasFilters ? (
          <EmptyState icon={Search} title={t("noMatchTitle")} description={t("noMatchBody")} />
        ) : (
          <EmptyState
            icon={FileText}
            title={t("emptyTitle")}
            description={t("emptyBody")}
            action={
              <Button asChild>
                <Link href="/upload">{tc("uploadReport")}</Link>
              </Button>
            }
          />
        )
      ) : data ? (
        <>
          <p className="text-sm text-muted-foreground" aria-live="polite" data-testid="reports-count">
            {t("count", { count: data.total })}
          </p>
          <ul className="space-y-3" data-testid="reports-list" aria-busy={query.isFetching}>
            {data.items.map((r) => (
              <li key={r.id} className="rounded-2xl border border-border bg-card p-4 shadow-soft sm:p-5" data-testid="report-item">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                  <span className="hidden size-11 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary sm:flex">
                    <FileText className="size-5" aria-hidden />
                  </span>
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={reportHref(r)} className="min-w-0 truncate font-semibold hover:text-primary hover:underline" title={r.display_name}>
                        {r.display_name}
                      </Link>
                      {r.is_demo ? <Badge variant="muted">{t("demo")}</Badge> : null}
                    </div>
                    <p className="text-sm text-muted-foreground">
                      {[
                        r.report_date ? t("reportDate", { date: formatDate(r.report_date, locale) }) : null,
                        t("uploaded", { date: formatDate(r.created_at, locale) }),
                        r.lab_name,
                        r.report_type ? t(`types.${typeKey(r.report_type)}`) : null,
                        r.page_count ? t("pages", { count: r.page_count }) : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                    {r.family_member_name ? <p className="text-sm font-medium text-primary">{t("forMember", { name: r.family_member_name })}</p> : null}
                    <div className="flex flex-wrap gap-2">
                      <ReportStatusBadge status={r.status} />
                      {r.urgency_level ? <UrgencyBadge urgency={r.urgency_level} /> : null}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 sm:justify-end" role="group" aria-label={t("actions", { name: r.display_name })}>
                    <Button asChild size="sm" variant="outline">
                      <Link href={reportHref(r)} aria-label={t("openReport", { name: r.display_name })}>
                        {r.status === "analyzed" ? t("open") : t("viewProgress")}
                      </Link>
                    </Button>
                    {r.status === "failed" ? (
                      <Button size="sm" variant="secondary" onClick={() => retry.mutate(r)} disabled={retry.isPending} data-testid="report-retry">
                        <RotateCcw aria-hidden />
                        {retry.isPending && retry.variables?.id === r.id ? t("retrying") : t("retry")}
                      </Button>
                    ) : null}
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-emergency-strong hover:bg-emergency-soft"
                      onClick={() => setToDelete(r)}
                      aria-label={t("deleteReport", { name: r.display_name })}
                      data-testid="report-delete"
                    >
                      <Trash2 aria-hidden />
                      <span className="sm:sr-only lg:not-sr-only">{t("delete")}</span>
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {retry.isError ? <ErrorState error={retry.error} /> : null}
          {pages > 1 ? (
            <nav aria-label={tc("pagination", { page, pages })} className="flex items-center justify-between gap-3">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => updateParams({ page: String(page - 1) }, false)}>
                <ChevronLeft aria-hidden />
                {tc("previous")}
              </Button>
              <span className="text-sm text-muted-foreground">{tc("pagination", { page, pages })}</span>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => updateParams({ page: String(page + 1) }, false)}>
                {tc("next")}
                <ChevronRight aria-hidden />
              </Button>
            </nav>
          ) : null}
        </>
      ) : null}

      <AlertDialog open={toDelete !== null} onOpenChange={(open) => !open && !del.isPending && setToDelete(null)}>
        <AlertDialogContent data-testid="delete-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>{t("deleteTitle")}</AlertDialogTitle>
            <AlertDialogDescription>{t("deleteBody", { name: toDelete?.display_name ?? "" })}</AlertDialogDescription>
          </AlertDialogHeader>
          {del.isError ? <ErrorState error={del.error} /> : null}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={del.isPending}>{tc("cancel")}</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => {
                e.preventDefault();
                if (toDelete) del.mutate(toDelete.id);
              }}
              disabled={del.isPending}
              data-testid="confirm-delete"
            >
              {del.isPending ? tc("deleting") : t("deleteConfirm")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
