"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, BookOpen, ClipboardCheck, ExternalLink, FlaskConical, Gauge, Library, Lock, Play, RefreshCw, Scale } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/common/states";
import { FieldMessage } from "@/components/common/form-error";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import type { AdminDocument, ReviewRequest } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useSession } from "@/lib/hooks/use-session";

function Forbidden() {
  const t = useTranslations("errors");
  return <EmptyState icon={Lock} title={t("forbiddenTitle")} description={t("forbiddenBody")} />;
}

function Section({ query, children }: { query: { isLoading: boolean; isError: boolean; error: unknown; refetch: () => unknown }; children: React.ReactNode }) {
  const t = useTranslations("admin");
  if (query.isLoading) return <LoadingBlock lines={5} />;
  if (query.isError) {
    if (isApiError(query.error) && query.error.status === 403) return <Forbidden />;
    return <ErrorState title={t("loadFailed")} error={query.error} onRetry={() => void query.refetch()} />;
  }
  return <>{children}</>;
}

function JsonBlock({ value }: { value: unknown }) {
  return (
    <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-3 text-xs leading-relaxed">{JSON.stringify(value, null, 2)}</pre>
  );
}

function SourcesTab() {
  const t = useTranslations("admin");
  const q = useQuery({ queryKey: ["admin", "sources"], queryFn: api.admin.sources });
  return (
    <Section query={q}>
      <p className="mb-3 text-sm text-muted-foreground">{t("registryVersion", { version: q.data?.registry_version ?? "—" })}</p>
      <ul className="grid gap-3 lg:grid-cols-2">
        {q.data?.sources.map((s) => (
          <li key={s.id} className="rounded-xl border border-border bg-card p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-semibold">{s.name}</p>
                <p className="text-sm text-muted-foreground">{s.organization}</p>
              </div>
              <Badge variant={s.enabled ? "success" : "muted"}>{s.enabled ? t("source.enabled") : t("source.disabled")}</Badge>
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
              <dt className="text-muted-foreground">{t("source.license")}</dt>
              <dd className="truncate">{s.license ?? "—"}</dd>
              <dt className="text-muted-foreground">{t("source.tier")}</dt>
              <dd>{s.authority_tier ?? "—"}</dd>
              <dt className="text-muted-foreground">{t("source.category")}</dt>
              <dd>{s.evidence_category ?? "—"}</dd>
              <dt className="text-muted-foreground">{t("source.documents")}</dt>
              <dd className="tabular-nums">{s.active_documents}</dd>
            </dl>
            {s.blocked_reason ? <p className="mt-2 text-sm text-warning-strong">{t("source.blocked", { reason: s.blocked_reason })}</p> : null}
          </li>
        ))}
      </ul>
    </Section>
  );
}

function IngestionTab() {
  const t = useTranslations("admin.ingestion");
  const locale = useLocale();
  const queryClient = useQueryClient();
  const [sourceId, setSourceId] = useState("");
  const [mode, setMode] = useState<"ingest" | "update_check">("update_check");
  const sources = useQuery({ queryKey: ["admin", "sources"], queryFn: api.admin.sources });
  const jobs = useQuery({ queryKey: ["admin", "ingestion-jobs"], queryFn: api.admin.ingestionJobs, refetchInterval: 10_000 });
  const trigger = useMutation({
    mutationFn: () => api.admin.triggerIngestion({ source_id: sourceId || null, mode }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin", "ingestion-jobs"] }),
  });
  return (
    <div className="space-y-5">
      <Card className="p-5">
        <h3 className="font-semibold">{t("triggerTitle")}</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <div className="space-y-1.5">
            <Label htmlFor="ing-source">{t("sourceLabel")}</Label>
            <NativeSelect id="ing-source" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
              <option value="">{t("allSources")}</option>
              {sources.data?.sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </NativeSelect>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ing-mode">{t("modeLabel")}</Label>
            <NativeSelect id="ing-mode" value={mode} onChange={(e) => setMode(e.target.value as "ingest" | "update_check")}>
              <option value="update_check">{t("modes.update_check")}</option>
              <option value="ingest">{t("modes.ingest")}</option>
            </NativeSelect>
          </div>
          <Button onClick={() => trigger.mutate()} disabled={trigger.isPending}>
            <Play aria-hidden />
            {trigger.isPending ? t("triggering") : t("trigger")}
          </Button>
        </div>
        {trigger.isSuccess ? (
          <p role="status" className="mt-3 text-sm font-medium text-success-strong">
            {t("triggered")}
          </p>
        ) : null}
        {trigger.isError ? <ErrorState className="mt-3" error={trigger.error} /> : null}
      </Card>
      <div>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="font-semibold">{t("jobsTitle")}</h3>
          <Button variant="ghost" size="sm" onClick={() => void jobs.refetch()}>
            <RefreshCw aria-hidden />
          </Button>
        </div>
        <Section query={jobs}>
          {jobs.data?.length ? (
            <ul className="space-y-2">
              {jobs.data.map((j) => (
                <li key={j.id} className="rounded-xl border border-border bg-card p-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={j.status === "completed" ? "success" : j.status === "failed" ? "emergency" : "info"}>{j.status}</Badge>
                    <span className="font-medium">{j.source_id ?? t("allSources")}</span>
                    <span className="text-muted-foreground">· {j.mode}</span>
                    <span className="text-muted-foreground">· {t("trigger_label", { trigger: j.trigger })}</span>
                  </div>
                  <p className="mt-1 text-muted-foreground">
                    {t("started", { date: formatDateTime(j.started_at, locale) })}
                    {j.finished_at ? ` · ${t("finished", { date: formatDateTime(j.finished_at, locale) })}` : ` · ${t("running")}`}
                  </p>
                  {j.error ? <p className="mt-1 text-emergency-strong">{j.error}</p> : null}
                  {j.stats && Object.keys(j.stats).length ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {Object.entries(j.stats)
                        .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
                        .join(" · ")}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t("empty")}</p>
          )}
        </Section>
      </div>
    </div>
  );
}

function ReviewDialog({ doc, onClose }: { doc: AdminDocument | null; onClose: () => void }) {
  const t = useTranslations("admin.documents");
  const tc = useTranslations("common");
  const queryClient = useQueryClient();
  const [decision, setDecision] = useState<ReviewRequest["decision"]>("approved");
  const [reviewType, setReviewType] = useState<ReviewRequest["review_type"]>("editorial");
  const [reviewer, setReviewer] = useState("");
  const [notes, setNotes] = useState("");
  const [reviewerError, setReviewerError] = useState(false);
  const mutation = useMutation({
    mutationFn: () => api.admin.reviewDocument(doc!.id, { decision, review_type: reviewType, reviewer_label: reviewer.trim(), notes: notes.trim() || undefined }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "documents"] });
      onClose();
    },
  });
  return (
    <Dialog open={doc !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent closeLabel={tc("close")} aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>{t("reviewTitle", { title: doc?.title ?? "" })}</DialogTitle>
        </DialogHeader>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (reviewer.trim().length < 2) {
              setReviewerError(true);
              return;
            }
            mutation.mutate();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="rv-decision">{t("decision")}</Label>
              <NativeSelect id="rv-decision" value={decision} onChange={(e) => setDecision(e.target.value as ReviewRequest["decision"])}>
                {(["approved", "needs_changes", "rejected"] as const).map((d) => (
                  <option key={d} value={d}>
                    {t(`decisions.${d}`)}
                  </option>
                ))}
              </NativeSelect>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rv-type">{t("reviewType")}</Label>
              <NativeSelect id="rv-type" value={reviewType} onChange={(e) => setReviewType(e.target.value as ReviewRequest["review_type"])}>
                {(["editorial", "clinical"] as const).map((d) => (
                  <option key={d} value={d}>
                    {t(`reviewTypes.${d}`)}
                  </option>
                ))}
              </NativeSelect>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rv-reviewer">{t("reviewer")}</Label>
            <Input
              id="rv-reviewer"
              value={reviewer}
              onChange={(e) => {
                setReviewer(e.target.value);
                setReviewerError(false);
              }}
              maxLength={120}
              aria-invalid={reviewerError}
              aria-describedby={reviewerError ? "rv-reviewer-error" : undefined}
            />
            <FieldMessage id="rv-reviewer-error">{reviewerError ? t("reviewerRequired") : null}</FieldMessage>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rv-notes">{t("notes")}</Label>
            <Textarea id="rv-notes" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />
          </div>
          {mutation.isError ? <ErrorState error={mutation.error} /> : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {tc("cancel")}
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {t("submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function DocumentsTab() {
  const t = useTranslations("admin.documents");
  const tc = useTranslations("common");
  const [status, setStatus] = useState("");
  const [reviewing, setReviewing] = useState<AdminDocument | null>(null);
  const q = useQuery({ queryKey: ["admin", "documents", status], queryFn: () => api.admin.documents(status ? { status } : undefined) });
  return (
    <div className="space-y-4">
      <div className="max-w-xs space-y-1.5">
        <Label htmlFor="doc-status">{t("statusFilter")}</Label>
        <NativeSelect id="doc-status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">{tc("all")}</option>
          {["active", "archived", "pending_review", "superseded"].map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </NativeSelect>
      </div>
      <Section query={q}>
        {q.data?.length ? (
          <ul className="space-y-2">
            {q.data.map((d) => (
              <li key={d.id} className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <p className="font-semibold">{d.title}</p>
                  <p className="text-sm text-muted-foreground">
                    {d.source_id} · v{d.version ?? "—"} · {t("chunks", { count: d.chunks })}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="outline">{d.status}</Badge>
                    <Badge variant={d.review_status === "clinician_approved" ? "success" : "neutral"}>{d.review_status.replace(/_/g, " ")}</Badge>
                    {d.evidence_category ? <Badge variant="muted">{d.evidence_category.replace(/_/g, " ")}</Badge> : null}
                  </div>
                </div>
                <div className="flex shrink-0 gap-2">
                  {d.url ? (
                    <Button asChild size="sm" variant="ghost">
                      <a href={d.url} target="_blank" rel="noopener noreferrer">
                        <ExternalLink aria-hidden />
                        <span className="sr-only">
                          {d.title} {tc("opensInNewTab")}
                        </span>
                      </a>
                    </Button>
                  ) : null}
                  <Button size="sm" variant="outline" onClick={() => setReviewing(d)}>
                    <ClipboardCheck aria-hidden />
                    {t("review")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">{t("empty")}</p>
        )}
      </Section>
      <ReviewDialog key={reviewing?.id ?? "none"} doc={reviewing} onClose={() => setReviewing(null)} />
    </div>
  );
}

function RulesTab() {
  const t = useTranslations("admin.rules");
  const q = useQuery({ queryKey: ["admin", "rules"], queryFn: api.admin.clinicalRules });
  return (
    <div className="space-y-4">
      <Alert variant="warning" role="note">
        <FlaskConical aria-hidden />
        <AlertDescription className="font-semibold text-foreground">{t("synthetic")}</AlertDescription>
      </Alert>
      <Section query={q}>
        {q.data?.length ? (
          <ul className="space-y-2">
            {q.data.map((r) => {
              const active = r.versions.find((v) => v.version === r.active_version) ?? r.versions[0];
              return (
                <li key={r.id} className="rounded-xl border border-border bg-card p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold">{r.name}</p>
                    <Badge variant="warning">{t("synthetic")}</Badge>
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">
                    <code className="rounded bg-muted px-1">{r.id}</code> · {t("type", { type: r.rule_type })}
                    {r.analyte_code ? ` · ${t("analyte", { analyte: r.analyte_code })}` : ""} · {t("active", { version: r.active_version ?? "—" })} ·{" "}
                    {t("versions", { count: r.versions.length })}
                  </p>
                  {active ? (
                    <details className="mt-2 text-sm">
                      <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium text-primary">{t("definition")}</summary>
                      <p className="mb-2 text-muted-foreground">
                        {active.ruleset_version} · {active.review_status} · {active.population ? t("population", { population: active.population }) : null} ·{" "}
                        {active.approved_by ? t("approvedBy", { name: active.approved_by }) : t("notApproved")}
                      </p>
                      <JsonBlock value={active.definition} />
                    </details>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">{t("empty")}</p>
        )}
      </Section>
    </div>
  );
}

function EvaluationsTab() {
  const t = useTranslations("admin.evaluations");
  const locale = useLocale();
  const q = useQuery({ queryKey: ["admin", "evaluations"], queryFn: api.admin.evaluations });
  return (
    <Section query={q}>
      {q.data?.length ? (
        <ul className="space-y-3">
          {q.data.map((e) => (
            <li key={e.id} className="rounded-xl border border-border bg-card p-4">
              <p className="font-semibold">{t("suite", { suite: e.suite })}</p>
              <p className="text-sm text-muted-foreground">{formatDateTime(e.created_at, locale)}</p>
              {e.notes ? <p className="mt-1 text-sm">{e.notes}</p> : null}
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">{t("metrics")}</p>
                  <JsonBlock value={e.metrics} />
                </div>
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">{t("configuration")}</p>
                  <JsonBlock value={e.configuration} />
                </div>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">{t("empty")}</p>
      )}
    </Section>
  );
}

function CountList({ data }: { data: Record<string, number> | undefined }) {
  const t = useTranslations("admin.health");
  const entries = Object.entries(data ?? {});
  if (!entries.length) return <p className="text-sm text-muted-foreground">{t("none")}</p>;
  return (
    <dl className="space-y-1 text-sm">
      {entries.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3">
          <dt className="truncate text-muted-foreground">{k}</dt>
          <dd className="font-medium tabular-nums">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function HealthTab() {
  const t = useTranslations("admin.health");
  const q = useQuery({ queryKey: ["admin", "health"], queryFn: api.admin.systemHealth, refetchInterval: 30_000 });
  const d = q.data;
  return (
    <Section query={q}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Card className="p-4">
          <p className="text-sm text-muted-foreground">{t("totalReports")}</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">{d?.total_reports ?? 0}</p>
        </Card>
        <Card className="p-4">
          <p className="text-sm text-muted-foreground">{t("workflowErrors")}</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">{d?.workflow_errors_last_24h ?? 0}</p>
        </Card>
        {(
          [
            ["jobs", d?.jobs_by_status],
            ["failures", d?.failures_last_24h],
            ["knowledge", d?.knowledge_documents],
            ["embeddings", d?.embeddings],
          ] as const
        ).map(([key, data]) => (
          <Card key={key} className="p-4">
            <h3 className="mb-2 font-semibold">{t(key)}</h3>
            <CountList data={data} />
          </Card>
        ))}
      </div>
      {d?.note ? <p className="mt-3 text-xs text-muted-foreground">{d.note}</p> : null}
    </Section>
  );
}

const TABS = [
  { value: "sources", icon: Library, Comp: SourcesTab },
  { value: "ingestion", icon: Activity, Comp: IngestionTab },
  { value: "documents", icon: BookOpen, Comp: DocumentsTab },
  { value: "rules", icon: Scale, Comp: RulesTab },
  { value: "evaluations", icon: Gauge, Comp: EvaluationsTab },
  { value: "health", icon: Activity, Comp: HealthTab },
] as const;

export function AdminView() {
  const t = useTranslations("admin");
  const { data: user, isLoading } = useSession();
  const [tab, setTab] = useState<(typeof TABS)[number]["value"]>("sources");
  if (isLoading) return <LoadingBlock lines={4} />;
  if (user?.role !== "admin") {
    return (
      <div className="space-y-6">
        <PageHeader title={t("title")} />
        <Forbidden />
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <p className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
        <Lock className="size-4" aria-hidden />
        {t("noPatientData")}
      </p>
      <Tabs value={tab} onValueChange={(v) => setTab(v as typeof tab)}>
        <TabsList aria-label={t("title")}>
          {TABS.map(({ value, icon: Icon }) => (
            <TabsTrigger key={value} value={value}>
              <Icon className="size-4" aria-hidden />
              {t(`tabs.${value}`)}
            </TabsTrigger>
          ))}
        </TabsList>
        {TABS.map(({ value, Comp }) => (
          <TabsContent key={value} value={value}>
            {tab === value ? <Comp /> : null}
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
