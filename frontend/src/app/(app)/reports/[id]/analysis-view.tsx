"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { replaceEqualDeep, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookMarked,
  ClipboardList,
  Download,
  FileSearch,
  HeartPulse,
  Info,
  Languages,
  Lightbulb,
  Loader2,
  MapPin,
  Microscope,
  RotateCcw,
  Sparkles,
  Stethoscope,
  TableProperties,
  TriangleAlert,
} from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState, LoadingBlock } from "@/components/common/states";
import {
  AboutAnalysis,
  DownloadCard,
  EducationSection,
  ExplanationsSection,
  FindCareCard,
  FindingsList,
  FollowUpSection,
  NextActionCard,
  OriginalReportCard,
  ResultsSection,
  Section,
} from "@/components/results/analysis-sections";
import { CitationProvider, CitationsList } from "@/components/results/citations";
import { EmergencyBanner } from "@/components/safety/emergency-banner";
import { SymptomCheck } from "@/components/safety/symptom-check";
import { UrgencySummary } from "@/components/safety/urgency-summary";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import type { Analysis, ContextUpdateResponse, SafetyAssessment } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { usePublicConfig } from "@/lib/hooks/use-public-config";
import { ACTIVE_JOB_STATUSES } from "@/lib/stages";
import { isLocale } from "@/i18n/config";

/** Analysis plus a client-side marker: view/education carried over from the previous version. */
type DisplayAnalysis = Analysis & { staleView?: boolean };

/**
 * A symptom-check re-analysis creates a new analysis version that is "preliminary" (no
 * explanation yet) until it completes. Keep showing the previous explanation meanwhile.
 */
export function keepPreviousView(oldData: unknown, newData: unknown): unknown {
  const prev = oldData as DisplayAnalysis | undefined;
  const next = newData as DisplayAnalysis | undefined;
  if (next && !next.view && next.status === "preliminary" && prev?.view && prev.report_id === next.report_id) {
    return { ...next, view: prev.view, education: prev.education, staleView: true };
  }
  return replaceEqualDeep(oldData, newData);
}

function hasSafety(s: Analysis["safety"] | undefined): s is SafetyAssessment {
  return Boolean(s && typeof s === "object" && "urgency" in s);
}

export function AnalysisView({ reportId }: { reportId: string }) {
  const t = useTranslations("results");
  const th = useTranslations("history");
  const te = useTranslations("errors");
  const tl = useTranslations("language");
  const locale = useLocale();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: config } = usePublicConfig();
  const emergencyNumber = config?.emergency_number ?? "112";
  const [refreshJobId, setRefreshJobId] = useState<string | null>(null);

  const analysisQuery = useQuery({
    queryKey: ["analysis", reportId],
    queryFn: () => api.analysis(reportId),
    retry: false,
    structuralSharing: keepPreviousView,
    // Keep polling while only the preliminary (safety-first) result exists.
    refetchInterval: (q) => ((q.state.data as DisplayAnalysis | undefined)?.status === "preliminary" ? 3000 : false),
  });
  const analysis = analysisQuery.data as DisplayAnalysis | undefined;
  const notReady = isApiError(analysisQuery.error) && analysisQuery.error.code === "analysis_not_ready";

  const reportQuery = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => api.report(reportId),
    enabled: notReady || (analysis ? !analysis.view : false),
    refetchInterval: notReady ? 3000 : false,
  });

  // Background re-analysis after the symptom check: poll that job, then refresh the analysis.
  const refreshJob = useQuery({
    queryKey: ["job", refreshJobId],
    queryFn: () => api.job(refreshJobId!),
    enabled: Boolean(refreshJobId),
    refetchInterval: (q) => (!q.state.data || ACTIVE_JOB_STATUSES.has(q.state.data.status) ? 2000 : false),
  });
  useEffect(() => {
    const status = refreshJob.data?.status;
    if (status && !ACTIVE_JOB_STATUSES.has(status)) {
      void queryClient.invalidateQueries({ queryKey: ["analysis", reportId] }).then(() => setRefreshJobId(null));
    }
  }, [refreshJob.data?.status, queryClient, reportId]);

  // If the job is still running and nothing is ready, go to the live progress page.
  const latestJob = reportQuery.data?.report.latest_job;
  useEffect(() => {
    if (notReady && latestJob && (ACTIVE_JOB_STATUSES.has(latestJob.status) || latestJob.status === "requires_clarification")) {
      router.replace(`/reports/${reportId}/processing`);
    }
  }, [notReady, latestJob, reportId, router]);

  const rerun = useMutation({
    mutationFn: () => api.reanalyze(reportId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["report", reportId] });
      router.push(`/reports/${reportId}/processing`);
    },
  });

  function onSymptomsUpdated(result: ContextUpdateResponse) {
    queryClient.setQueryData<DisplayAnalysis>(["analysis", reportId], (old) =>
      old ? { ...old, safety: result.safety, urgency_level: result.safety.urgency } : old,
    );
    void queryClient.invalidateQueries({ queryKey: ["reports"] });
    if (result.job_id) setRefreshJobId(result.job_id);
  }

  if (analysisQuery.isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader title={t("loadingTitle")} />
        <LoadingBlock lines={8} />
      </div>
    );
  }

  if (analysisQuery.isError) {
    if (notReady) {
      const failed = latestJob?.status === "failed" || latestJob?.status === "cancelled";
      return (
        <div className="mx-auto max-w-2xl space-y-6">
          <PageHeader title={reportQuery.data?.report.display_name ?? t("reportFallbackName")} />
          <Card className="space-y-4 p-6">
            <div className="flex items-start gap-3">
              <Loader2 className={failed ? "hidden" : "mt-0.5 size-5 animate-spin text-primary"} aria-hidden />
              <div>
                <h2 className="font-semibold">{t("notReadyTitle")}</h2>
                <p className="text-sm text-muted-foreground">{failed ? latestJob?.error_message : t("notReadyBody")}</p>
              </div>
            </div>
            <Button asChild>
              <Link href={`/reports/${reportId}/processing`}>{t("viewProgress")}</Link>
            </Button>
          </Card>
        </div>
      );
    }
    const notFound = isApiError(analysisQuery.error) && analysisQuery.error.status === 404;
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <PageHeader title={t("title")} />
        <ErrorState error={analysisQuery.error} title={notFound ? te("reportNotFound") : undefined} onRetry={notFound ? undefined : () => void analysisQuery.refetch()} />
        <Button asChild variant="outline">
          <Link href="/reports">{te("goDashboard")}</Link>
        </Button>
      </div>
    );
  }

  if (!analysis) return null;

  // While a background refresh is running, the last complete explanation is still shown.
  const usingCachedView = Boolean(analysis.staleView);
  const view = analysis.view;
  const education = analysis.education;
  const safety = hasSafety(analysis.safety) ? analysis.safety : null;
  const reportMeta = view?.report;
  const title = reportMeta?.display_name ?? reportQuery.data?.report.display_name ?? t("reportFallbackName");
  const subtitleParts = [
    analysis.family_member_name ? th("forMember", { name: analysis.family_member_name }) : null,
    reportMeta?.lab_name,
    reportMeta?.report_date ? formatDate(reportMeta.report_date, locale) : null,
  ].filter(Boolean);
  const isPreliminary = analysis.status === "preliminary" && !usingCachedView;
  const isFailedSafe = analysis.status === "failed_safe";
  const refreshing = Boolean(refreshJobId) || usingCachedView;
  const viewLanguage = view?.language;
  const languageMismatch = viewLanguage && isLocale(viewLanguage) && viewLanguage !== locale;
  const savedSummaryText = [view?.summary.overall, view?.summary.plain_language].filter((s) => s && s.trim()).join("\n\n");
  const reportType = view?.report?.report_type ?? reportQuery.data?.report.report_type;
  const unsupportedAssessment =
    (safety?.reasons.some((reason) => reason.rule_id === "coverage.unsupported") ?? false) ||
    reportType === "unsupported" ||
    reportType === "unknown";
  const staleUnsupportedSummary =
    unsupportedAssessment &&
    /could not reliably assess this report|cannot provide an explanation/i.test(savedSummaryText);
  const summaryText = staleUnsupportedSummary ? t("staleUnsupportedSummary") : savedSummaryText;
  const nextAction = staleUnsupportedSummary
    ? t("staleUnsupportedNextAction")
    : unsupportedAssessment
      ? t("unsupportedNextAction")
      : safety?.recommended_action || view?.next_action;

  return (
    <CitationProvider citations={view?.citations ?? []}>
      <div className="space-y-8" data-testid="analysis-page" data-status={analysis.status}>
        <PageHeader
          title={title}
          description={subtitleParts.length ? subtitleParts.join(" · ") : undefined}
          eyebrow={
            <span className="flex flex-wrap items-center gap-2">
              <span>{t("title")}</span>
              {isPreliminary ? <Badge variant="info">{t("preliminaryBadge")}</Badge> : null}
            </span>
          }
          actions={safety ? <UrgencyBadge urgency={safety.urgency} showState size="lg" /> : null}
        />

        {/* 1. Emergency warning */}
        {safety ? (
          <EmergencyBanner urgency={safety.urgency} safety={safety} emergencyNumber={emergencyNumber} reportId={reportId} preliminary={isPreliminary} />
        ) : null}

        {isPreliminary ? (
          <Alert variant="info" role="status" data-testid="preliminary-state">
            <Loader2 className="animate-spin" aria-hidden />
            <AlertTitle>{t("preliminaryTitle")}</AlertTitle>
            <AlertDescription>{t("preliminaryBody")}</AlertDescription>
          </Alert>
        ) : null}
        {isFailedSafe ? (
          <Alert variant="warning" role="alert">
            <TriangleAlert aria-hidden />
            <AlertTitle>{t("failedSafeTitle")}</AlertTitle>
            <AlertDescription>
              <p>{t("failedSafeBody")}</p>
              <Button asChild size="sm" variant="outline" className="mt-3">
                <Link href={`/reports/${reportId}/processing`}>
                  <RotateCcw aria-hidden />
                  {t("viewProgress")}
                </Link>
              </Button>
            </AlertDescription>
          </Alert>
        ) : null}
        {refreshing ? (
          <Alert variant="info" role="status" data-testid="refreshing-state">
            <Loader2 className="animate-spin" aria-hidden />
            <AlertTitle>{t("refreshingTitle")}</AlertTitle>
            <AlertDescription>{t("refreshingBody")}</AlertDescription>
          </Alert>
        ) : null}
        {languageMismatch ? (
          <Alert variant="default">
            <Languages aria-hidden />
            <AlertDescription className="text-foreground">
              <p>{t("languageMismatch", { language: tl(viewLanguage) })}</p>
              <Button size="sm" variant="outline" className="mt-2" onClick={() => rerun.mutate()} disabled={rerun.isPending}>
                {rerun.isPending ? t("rerunning") : t("rerun")}
              </Button>
            </AlertDescription>
          </Alert>
        ) : null}

        {/* 2. Simple overall explanation */}
        <Section id="summary" title={t("sections.summary")} icon={Sparkles}>
          <div className="space-y-4">
            {safety ? <UrgencySummary safety={safety} reportType={reportType} /> : null}
            {view ? (
              <Card className="p-5 sm:p-6">
                <p className="whitespace-pre-line text-[15px] leading-relaxed" data-testid="summary-text">
                  {summaryText || t("summaryFallback")}
                </p>
                {view.results.length ? (
                  <p className="mt-3 text-sm text-muted-foreground">
                    {t("resultsCount", { count: view.results.length })} ·{" "}
                    {t("outsideCount", { count: view.results.filter((r) => r.comparison === "above_range" || r.comparison === "below_range").length })}
                  </p>
                ) : null}
              </Card>
            ) : null}
          </div>
        </Section>

        {/* 3. Recommended next action */}
        {nextAction ? <NextActionCard text={nextAction} /> : null}
        {unsupportedAssessment && analysis.status === "completed" ? (
          <div className="flex justify-end">
            <Button size="sm" variant="outline" onClick={() => rerun.mutate()} disabled={rerun.isPending}>
              {rerun.isPending ? t("rerunning") : t("rerun")}
            </Button>
          </div>
        ) : null}

        {/* Emergency symptom check (deterministic, updates urgency immediately) */}
        {safety ? (
          <SymptomCheck
            reportId={reportId}
            completed={!safety.symptom_check_recommended}
            emergencyNumber={emergencyNumber}
            onUpdated={onSymptomsUpdated}
          />
        ) : null}

        {view ? (
          <>
            {/* 4. Important findings */}
            <Section id="findings" title={t("sections.findings")} icon={Stethoscope}>
              <FindingsList findings={view.important_findings} />
            </Section>

            {/* 5. Results */}
            <Section id="results" title={t("sections.results")} icon={TableProperties}>
              <ResultsSection results={view.results} />
            </Section>

            {/* 6. Evidence-supported explanations */}
            <Section id="explanations" title={t("sections.explanations")} icon={Microscope}>
              <ExplanationsSection view={view} />
            </Section>

            {/* 7. Precautions & health education */}
            <Section id="education" title={t("sections.education")} icon={HeartPulse}>
              <EducationSection education={education} labels={view.education_labels} />
            </Section>

            {/* 8. Follow-up */}
            <Section id="follow-up" title={t("sections.followUp")} icon={ClipboardList}>
              <FollowUpSection view={view} education={education} />
            </Section>

            {/* 9. Citations */}
            <Section id="citations" title={t("sections.citations")} icon={BookMarked}>
              <CitationsList />
            </Section>
          </>
        ) : null}

        <div className="grid gap-6 lg:grid-cols-2">
          {/* 10. View original report */}
          <Section id="original" title={t("sections.original")} icon={FileSearch}>
            <OriginalReportCard reportId={reportId} />
          </Section>
          {/* 11. Download */}
          <Section id="download" title={t("sections.download")} icon={Download}>
            <DownloadCard reportId={reportId} ready={analysis.status === "completed" && Boolean(analysis.view) && !refreshing} />
          </Section>
        </div>

        {/* 12. Find medical care */}
        {safety?.offer_facility_search ? (
          <Section id="care" title={t("sections.care")} icon={MapPin}>
            <FindCareCard reportId={reportId} safety={safety} />
          </Section>
        ) : null}

        {/* Limitations, generation mode, research-prototype disclaimer — always shown */}
        {safety ? (
          <Section id="about" title={t("sections.limitations")} icon={Info}>
            <AboutAnalysis view={view} safety={safety} versions={analysis.versions} isDemo={analysis.is_demo} />
          </Section>
        ) : (
          <Alert variant="brand">
            <Lightbulb aria-hidden />
            <AlertDescription>{t("prototypeDisclaimer")}</AlertDescription>
          </Alert>
        )}
      </div>
    </CitationProvider>
  );
}
