"use client";

import { useId, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Info, LineChart as LineChartIcon } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/common/states";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";
import { ComparisonIndicator } from "@/components/results/result-views";
import { api } from "@/lib/api/endpoints";
import type { TrendSeries } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

function ChartLoading() {
  return <Skeleton className="h-64 w-full sm:h-72" />;
}

// Recharts is only downloaded when a chart is actually rendered.
const TrendChart = dynamic(() => import("@/components/trends/trend-chart"), { ssr: false, loading: ChartLoading });

function seriesKey(s: TrendSeries): string {
  return `${s.analyte_code}|${s.unit}|${s.specimen ?? ""}`;
}

function SeriesCard({ series }: { series: TrendSeries }) {
  const t = useTranslations("trends");
  const locale = useLocale();
  const id = useId();
  const [showTable, setShowTable] = useState(false);
  const latest = series.points[series.points.length - 1];
  const first = series.points[0];
  return (
    <Card className="p-5 sm:p-6" data-testid="trend-series">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-baseline sm:justify-between">
        <h2 className="text-lg font-semibold">
          {series.name} <span className="text-sm font-normal text-muted-foreground">({series.unit})</span>
        </h2>
        <p className="text-sm text-muted-foreground">{t("points", { count: series.points.length })}</p>
      </div>
      {latest ? (
        <p className="mt-1 text-sm text-muted-foreground">
          {t("latest", { value: latest.value, unit: series.unit, date: formatDate(latest.date, locale) })}
        </p>
      ) : null}

      <div className="mt-4">
        {series.points.length >= 2 ? (
          <TrendChart series={series} />
        ) : (
          <p className="rounded-xl border border-dashed border-border bg-muted/40 p-4 text-sm text-muted-foreground">{t("singlePoint")}</p>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {series.reference_intervals_vary ? (
          <span className="flex items-center gap-1.5">
            <Info className="size-3.5" aria-hidden />
            {t("intervalsVary")}
          </span>
        ) : first && (first.ref_low != null || first.ref_high != null) && series.points.length >= 2 ? (
          <span className="flex items-center gap-1.5">
            <span className="inline-block size-3 rounded-sm bg-[var(--chart-band)] ring-1 ring-border" aria-hidden />
            {t("referenceBand")}
          </span>
        ) : null}
      </div>

      <button
        type="button"
        className="mt-3 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary"
        aria-expanded={showTable}
        aria-controls={`${id}-table`}
        onClick={() => setShowTable((v) => !v)}
      >
        {t("tableToggle")}
        <ChevronDown className={cn("size-4 transition-transform", showTable && "rotate-180")} aria-hidden />
      </button>
      <div id={`${id}-table`} hidden={!showTable} className="relative mt-2 overflow-x-auto rounded-xl border border-border">
        <table className="w-full min-w-[520px] text-sm">
          <caption className="sr-only">{t("tableCaption", { name: series.name })}</caption>
          <thead>
            <tr className="border-b border-border bg-muted/60 text-left text-xs font-semibold text-muted-foreground">
              <th scope="col" className="px-3 py-2">
                {t("date")}
              </th>
              <th scope="col" className="px-3 py-2">
                {t("value", { unit: series.unit })}
              </th>
              <th scope="col" className="px-3 py-2">
                {t("original")}
              </th>
              <th scope="col" className="px-3 py-2">
                {t("report")}
              </th>
            </tr>
          </thead>
          <tbody>
            {series.points.map((p, i) => (
              <tr key={`${p.report_id}-${i}`} className="border-b border-border last:border-b-0">
                <td className="px-3 py-2 whitespace-nowrap">
                  {formatDate(p.date, locale)}
                  {p.date_source === "upload" ? <span className="ml-1 text-xs text-muted-foreground">({t("estimatedDate")})</span> : null}
                </td>
                <td className="px-3 py-2 tabular-nums">
                  <span className="font-medium">{p.value}</span>
                  <ComparisonIndicator
                    comparison={p.comparison}
                    label={t(`comparison.${(["above_range", "below_range", "within_range"] as const).find((c) => c === p.comparison) ?? "other"}`)}
                    className="ml-2 align-middle text-xs"
                  />
                </td>
                <td className="px-3 py-2 tabular-nums text-muted-foreground">
                  {p.original_value} {p.original_unit ?? ""}
                </td>
                <td className="px-3 py-2">
                  <Link href={`/reports/${p.report_id}`} className="text-primary hover:underline">
                    {p.report_name}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function TrendsView() {
  const t = useTranslations("trends");
  const tc = useTranslations("common");
  const tf = useTranslations("profile.family");
  const ids = useId();
  const [selected, setSelected] = useState("");
  const [familyMemberId, setFamilyMemberId] = useState("");
  const familyMembersQuery = useQuery({ queryKey: ["familyMembers", true], queryFn: () => api.familyMembers(true) });
  const query = useQuery({ queryKey: ["trends", familyMemberId], queryFn: () => api.trends(undefined, familyMemberId || null) });
  const data = query.data;
  const series = data?.series ?? [];
  const shown = selected ? series.filter((s) => seriesKey(s) === selected) : series;
  const excluded = data ? Object.values(data.excluded_counts).reduce((a, b) => a + b, 0) : 0;

  return (
    <div className="space-y-6">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <Alert variant="info">
        <Info aria-hidden />
        <AlertDescription className="text-foreground">{t("note")}</AlertDescription>
      </Alert>

      {familyMembersQuery.data?.length ? (
        <div className="max-w-sm space-y-1.5">
          <Label htmlFor={`${ids}-person`}>{t("familyFilterLabel")}</Label>
          <NativeSelect id={`${ids}-person`} value={familyMemberId} onChange={(e) => { setFamilyMemberId(e.target.value); setSelected(""); }}>
            <option value="">{t("selfOption")}</option>
            {familyMembersQuery.data.map((member) => (
              <option key={member.id} value={member.id}>{member.display_name}{member.is_archived ? ` · ${tf("archivedBadge")}` : ""}</option>
            ))}
          </NativeSelect>
        </div>
      ) : null}

      {query.isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <CardSkeleton className="h-80" />
          <CardSkeleton className="h-80" />
        </div>
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : series.length === 0 ? (
        <EmptyState
          icon={LineChartIcon}
          title={t("emptyTitle")}
          description={t("emptyBody")}
          action={
            <Button asChild>
              <Link href="/upload">{tc("uploadReport")}</Link>
            </Button>
          }
        />
      ) : (
        <>
          <div className="max-w-sm space-y-1.5">
            <Label htmlFor={`${ids}-filter`}>{t("filterLabel")}</Label>
            <NativeSelect id={`${ids}-filter`} value={selected} onChange={(e) => setSelected(e.target.value)} data-testid="trends-filter">
              <option value="">{t("allTests")}</option>
              {series.map((s) => (
                <option key={seriesKey(s)} value={seriesKey(s)}>
                  {s.name} ({s.unit})
                </option>
              ))}
            </NativeSelect>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            {shown.map((s) => (
              <SeriesCard key={seriesKey(s)} series={s} />
            ))}
          </div>
          {excluded > 0 ? <p className="text-sm text-muted-foreground">{t("excluded", { count: excluded })}</p> : null}
          {data?.note ? <p className="text-xs text-muted-foreground">{data.note}</p> : null}
        </>
      )}
    </div>
  );
}
