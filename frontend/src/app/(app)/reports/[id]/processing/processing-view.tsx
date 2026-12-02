"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, Loader2, RotateCcw, XCircle } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState, LoadingBlock } from "@/components/common/states";
import { ClarificationForm } from "@/components/reports/clarification-form";
import { StageList } from "@/components/reports/stage-list";
import { EmergencyBanner } from "@/components/safety/emergency-banner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import type { Job, SafetyAssessment } from "@/lib/api/types";
import { useOpenOriginal } from "@/lib/hooks/use-open-original";
import { usePublicConfig } from "@/lib/hooks/use-public-config";
import { ACTIVE_JOB_STATUSES, collapseStages, isKnownStageLabel } from "@/lib/stages";
import { isHighUrgency } from "@/lib/urgency";

export const POLL_INTERVAL_MS = 2000;

export function ProcessingView({ reportId }: { reportId: string }) {
  const t = useTranslations("processing");
  const th = useTranslations("history");
  const ts = useTranslations("stages");
  const te = useTranslations("errors");
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: config } = usePublicConfig();
  const original = useOpenOriginal(reportId);
  const [jobOverride, setJobOverride] = useState<string | null>(null);
  const redirected = useRef(false);

  const reportQuery = useQuery({ queryKey: ["report", reportId], queryFn: () => api.report(reportId) });
  const latestJob = reportQuery.data?.report.latest_job ?? null;
  const jobId = jobOverride ?? latestJob?.id ?? null;

  const jobQuery = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.job(jobId!),
    enabled: Boolean(jobId),
    initialData: !jobOverride && latestJob && latestJob.id === jobId ? latestJob : undefined,
    initialDataUpdatedAt: 0,
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return !status || ACTIVE_JOB_STATUSES.has(status) ? POLL_INTERVAL_MS : false;
    },
    refetchIntervalInBackground: true,
  });
  const job = jobQuery.data;

  // Preliminary safety: shown the moment the safety stage reports urgent/emergency.
  const showPreliminary = isHighUrgency(job?.preliminary_urgency);
  const analysisQuery = useQuery({
    queryKey: ["analysis", reportId],
    queryFn: () => api.analysis(reportId),
    enabled: showPreliminary,
    retry: false,
  });
  const preliminarySafety =
    analysisQuery.data && "urgency" in analysisQuery.data.safety ? (analysisQuery.data.safety as SafetyAssessment) : null;

  useEffect(() => {
    if (job?.status === "completed" && !redirected.current) {
      redirected.current = true;
      void queryClient.invalidateQueries({ queryKey: ["analysis", reportId] });
      void queryClient.invalidateQueries({ queryKey: ["reports"] });
      void queryClient.invalidateQueries({ queryKey: ["report", reportId] });
      const timer = setTimeout(() => router.replace(`/reports/${reportId}`), 900);
      return () => clearTimeout(timer);
    }
  }, [job?.status, queryClient, reportId, router]);

  const retry = useMutation({
    mutationFn: (failedJobId: string) => api.retryJob(failedJobId),
    onSuccess: (newJob) => adoptJob(newJob),
  });
  const cancel = useMutation({
    mutationFn: (activeJobId: string) => api.cancelJob(activeJobId),
    onSuccess: (updated) => queryClient.setQueryData(["job", updated.id], updated),
  });
  const restart = useMutation({
    mutationFn: () => api.reanalyze(reportId),
    onSuccess: (newJob) => adoptJob(newJob),
  });

  function adoptJob(newJob: Job) {
    redirected.current = false;
    queryClient.setQueryData(["job", newJob.id], newJob);
    setJobOverride(newJob.id);
  }

  const stages = job ? collapseStages(job.stages, job.status, job.current_stage) : [];
  const running = stages.find((s) => s.status === "running");
  let liveText = "";
  if (job?.status === "queued") liveText = t("liveQueued");
  else if (job?.status === "completed") liveText = t("liveDone");
  else if (running) liveText = t("liveStage", { stage: isKnownStageLabel(running.label) ? ts(running.label) : ts("unknown") });

  if (reportQuery.isLoading) {
    return (
      <div className="mx-auto max-w-2xl">
        <PageHeader title={t("title")} />
        <LoadingBlock lines={6} />
      </div>
    );
  }
  if (reportQuery.isError) {
    const notFound = isApiError(reportQuery.error) && reportQuery.error.status === 404;
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <PageHeader title={t("title")} />
        <ErrorState error={reportQuery.error} title={notFound ? te("reportNotFound") : undefined} onRetry={notFound ? undefined : () => void reportQuery.refetch()} />
        <Button asChild variant="outline">
          <Link href="/reports">{t("backToReports")}</Link>
        </Button>
      </div>
    );
  }

  const report = reportQuery.data!.report;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title={t("title")}
        description={report.family_member_name ? `${th("forMember", { name: report.family_member_name })} · ${t("subtitle")}` : t("subtitle")}
        eyebrow={
          <span className="inline-flex items-center gap-1.5 text-muted-foreground">
            <FileText className="size-4" aria-hidden />
            <span className="truncate">{report.display_name}</span>
          </span>
        }
      />

      {showPreliminary ? (
        <EmergencyBanner
          urgency={job?.preliminary_urgency}
          safety={preliminarySafety}
          emergencyNumber={config?.emergency_number}
          reportId={reportId}
          preliminary={job?.status !== "completed"}
        />
      ) : null}

      <p className="sr-only" aria-live="polite" aria-atomic="true" data-testid="processing-live">
        {liveText}
      </p>

      {!jobId ? (
        <Card className="space-y-4 p-6">
          <p>{t("noJob")}</p>
          <Button onClick={() => restart.mutate()} disabled={restart.isPending}>
            {t("start")}
          </Button>
          {restart.isError ? <ErrorState error={restart.error} /> : null}
        </Card>
      ) : !job ? (
        jobQuery.isError ? (
          <ErrorState error={jobQuery.error} onRetry={() => void jobQuery.refetch()} />
        ) : (
          <LoadingBlock lines={6} />
        )
      ) : (
        <>
          {job.status === "requires_clarification" ? (
            <ClarificationForm
              job={job}
              onViewOriginal={() => void original.open()}
              onSubmitted={(updated) => queryClient.setQueryData(["job", updated.id], updated)}
            />
          ) : null}

          {job.status === "failed" ? (
            <Card className="border-emergency/40 p-6" role="alert" data-testid="processing-failed">
              <div className="flex items-start gap-3">
                <XCircle className="mt-0.5 size-6 shrink-0 text-emergency-strong" aria-hidden />
                <div className="space-y-2">
                  <h2 className="text-lg font-semibold">{t("failedTitle")}</h2>
                  {job.error_message ? <p className="text-[15px]">{job.error_message}</p> : null}
                  <p className="text-sm text-muted-foreground">{t("failedBody")}</p>
                  {showPreliminary ? <p className="text-sm text-muted-foreground">{t("failedSafeNote")}</p> : null}
                  {job.error_code ? <p className="text-xs text-muted-foreground">{job.error_code}</p> : null}
                </div>
              </div>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button onClick={() => retry.mutate(job.id)} disabled={retry.isPending} data-testid="retry-job">
                  <RotateCcw aria-hidden />
                  {retry.isPending ? t("retrying") : t("retry")}
                </Button>
                <Button asChild variant="outline">
                  <Link href="/reports">{t("backToReports")}</Link>
                </Button>
              </div>
              {retry.isError ? <ErrorState className="mt-4" error={retry.error} /> : null}
            </Card>
          ) : null}

          {job.status === "cancelled" ? (
            <Card className="space-y-3 p-6">
              <h2 className="text-lg font-semibold">{t("cancelledTitle")}</h2>
              <p className="text-sm text-muted-foreground">{t("cancelledBody")}</p>
              <Button onClick={() => restart.mutate()} disabled={restart.isPending}>
                <RotateCcw aria-hidden />
                {t("restart")}
              </Button>
              {restart.isError ? <ErrorState error={restart.error} /> : null}
            </Card>
          ) : null}

          {job.status === "completed" ? (
            <Card className="flex items-center gap-3 border-success/40 p-5" role="status">
              <CheckCircle2 className="size-6 text-success-strong" aria-hidden />
              <div className="flex-1">
                <p className="font-semibold">{t("completedTitle")}</p>
                <p className="text-sm text-muted-foreground">{t("completedBody")}</p>
              </div>
              <Button asChild size="sm">
                <Link href={`/reports/${reportId}`}>{t("openResults")}</Link>
              </Button>
            </Card>
          ) : null}

          <Card className="p-5 sm:p-6">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-base font-semibold">{t("stagesTitle")}</h2>
              {ACTIVE_JOB_STATUSES.has(job.status) ? (
                <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Loader2 className="size-3.5 animate-spin" aria-hidden />
                  {job.status === "queued" ? t("queued") : t("status.running")}
                </span>
              ) : null}
            </div>
            <StageList stages={job.stages} jobStatus={job.status} currentStage={job.current_stage} />
            {job.status === "queued" || job.status === "requires_clarification" ? (
              <div className="mt-4 border-t border-border pt-4">
                <Button variant="ghost" size="sm" onClick={() => cancel.mutate(job.id)} disabled={cancel.isPending} data-testid="cancel-job">
                  {cancel.isPending ? t("cancelling") : t("cancel")}
                </Button>
                {cancel.isError ? <ErrorState className="mt-3" error={cancel.error} /> : null}
              </div>
            ) : null}
          </Card>
        </>
      )}
      {original.error ? <ErrorState error={original.error} /> : null}
    </div>
  );
}
