"use client";

import { useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import {
  AlertOctagon,
  ArrowRight,
  BookOpen,
  CircleAlert,
  Download,
  ExternalLink,
  FileJson,
  FileText,
  GitCompareArrows,
  HelpCircle,
  Info,
  ListChecks,
  MapPin,
  ShieldAlert,
  TriangleAlert,
} from "lucide-react";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState } from "@/components/common/states";
import { api } from "@/lib/api/endpoints";
import type { AnalysisView, EducationCategory, EducationItem, EducationPlan, ImportantFinding, SafetyAssessment, ViewResult } from "@/lib/api/types";
import { useOpenOriginal } from "@/lib/hooks/use-open-original";
import { cn } from "@/lib/utils";
import { CitationChips } from "./citations";
import { isOutside, ResultCard, ResultsTable } from "./result-views";

export function Section({
  id,
  title,
  icon: Icon,
  children,
  className,
  description,
}: {
  id: string;
  title: string;
  icon?: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  children: React.ReactNode;
  className?: string;
  description?: React.ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("scroll-mt-28 space-y-3", className)}>
      <div className="space-y-1">
        <h2 id={`${id}-title`} className="flex items-center gap-2 text-lg font-semibold tracking-tight sm:text-xl">
          {Icon ? <Icon className="size-5 text-primary" aria-hidden /> : null}
          {title}
        </h2>
        {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

export function NextActionCard({ text }: { text: string }) {
  const t = useTranslations("results.sections");
  return (
    <Card className="border-brand/30 bg-primary-soft p-5 sm:p-6" data-testid="next-action">
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-card text-primary shadow-soft">
          <ArrowRight className="size-5" aria-hidden />
        </span>
        <div>
          <h2 id="next-action-title" className="text-sm font-semibold uppercase tracking-wide text-primary-soft-foreground">
            {t("nextAction")}
          </h2>
          <p className="mt-1 text-lg font-semibold leading-snug text-foreground">{text}</p>
        </div>
      </div>
    </Card>
  );
}

const FINDING_META: Record<string, { icon: typeof CircleAlert; variant: "emergency" | "warning" | "neutral" }> = {
  critical_value: { icon: AlertOctagon, variant: "emergency" },
  abnormal_value: { icon: TriangleAlert, variant: "warning" },
  inconsistency: { icon: GitCompareArrows, variant: "neutral" },
};

export function FindingsList({ findings }: { findings: ImportantFinding[] }) {
  const t = useTranslations("results");
  if (!findings.length) return <p className="rounded-xl border border-border bg-card p-4 text-sm text-muted-foreground">{t("noFindings")}</p>;
  return (
    <ul className="space-y-3">
      {findings.map((f, i) => {
        const meta = FINDING_META[f.type] ?? FINDING_META.abnormal_value;
        const Icon = meta.icon;
        const typeKey = (["critical_value", "abnormal_value", "inconsistency"] as const).find((k) => k === f.type) ?? "abnormal_value";
        return (
          <li key={i} className="rounded-2xl border border-border bg-card p-4 shadow-soft sm:p-5" data-testid="finding">
            <Badge variant={meta.variant}>
              <Icon aria-hidden />
              {t(`findingType.${typeKey}`)}
            </Badge>
            <p className="mt-2 font-semibold leading-snug">
              {f.title}
              {!f.explanation ? <CitationChips keys={f.evidence_keys} /> : null}
            </p>
            {f.explanation ? (
              <p className="mt-1.5 text-[15px] leading-relaxed text-foreground/85">
                {f.explanation}
                <CitationChips keys={f.evidence_keys} />
              </p>
            ) : null}
            {f.evidence_status === "insufficient" ? (
              <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                <Info className="size-3.5" aria-hidden />
                {t("evidenceInsufficient")}
              </p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function ResultsSection({ results }: { results: ViewResult[] }) {
  const t = useTranslations("results");
  const [filter, setFilter] = useState<"all" | "outside">("all");
  const outside = results.filter(isOutside);
  const shown = filter === "outside" ? outside : results;
  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted-foreground">
          {t("resultsCount", { count: results.length })} · {t("outsideCount", { count: outside.length })}
        </p>
        {outside.length > 0 ? (
          <div role="group" aria-label={t("sections.results")} className="inline-flex rounded-xl border border-border bg-muted p-1">
            {(["all", "outside"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                aria-pressed={filter === f}
                className={cn(
                  "min-h-10 rounded-lg px-3 text-sm font-medium text-muted-foreground transition-colors",
                  filter === f && "bg-card text-foreground shadow-soft",
                )}
              >
                {f === "all" ? t("filterAll") : t("filterOutside")}
              </button>
            ))}
          </div>
        ) : null}
      </div>
      <div className="space-y-3 md:hidden">
        {shown.map((r, i) => (
          <ResultCard key={r.id ?? i} result={r} />
        ))}
      </div>
      <div className="hidden md:block">
        <ResultsTable results={shown} />
      </div>
    </div>
  );
}

export function ExplanationsSection({ view }: { view: AnalysisView }) {
  const t = useTranslations("results");
  const hasAny = view.relationships.length > 0 || view.possible_significance.length > 0;
  if (!hasAny) return <p className="text-sm text-muted-foreground">{t("noExplanations")}</p>;
  return (
    <Accordion type="multiple" className="rounded-2xl border border-border bg-card px-4 sm:px-5">
      {view.possible_significance.length ? (
        <AccordionItem value="significance">
          <AccordionTrigger>{t("significanceTitle")}</AccordionTrigger>
          <AccordionContent>
            <ul className="space-y-3 text-[15px] leading-relaxed">
              {view.possible_significance.map((s, i) => (
                <li key={i}>
                  {s.statement}
                  <CitationChips keys={s.evidence_keys} />
                </li>
              ))}
            </ul>
          </AccordionContent>
        </AccordionItem>
      ) : null}
      {view.relationships.length ? (
        <AccordionItem value="relationships">
          <AccordionTrigger>{t("relationshipsTitle")}</AccordionTrigger>
          <AccordionContent>
            <ul className="space-y-3 text-[15px] leading-relaxed">
              {view.relationships.map((r, i) => (
                <li key={i}>
                  {r.explanation}
                  <CitationChips keys={r.evidence_keys} />
                </li>
              ))}
            </ul>
          </AccordionContent>
        </AccordionItem>
      ) : null}
    </Accordion>
  );
}

const EDUCATION_ORDER: EducationCategory[] = ["precautions", "foods_to_consider", "foods_to_limit", "lifestyle", "warning_signs"];
const DIET_LIFESTYLE: EducationCategory[] = ["foods_to_consider", "foods_to_limit", "lifestyle"];

function EducationList({ items, category }: { items: EducationItem[]; category: EducationCategory }) {
  const t = useTranslations("results");
  return (
    <div className="space-y-3">
      {category === "warning_signs" ? (
        <p className="flex items-start gap-2 rounded-lg bg-emergency-soft p-3 text-sm text-emergency-strong">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          {t("warningSignsNote")}
        </p>
      ) : null}
      <ul className="space-y-2.5 text-[15px] leading-relaxed">
        {items.map((item, i) => (
          <li key={i} className="flex gap-2">
            <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-brand" aria-hidden />
            <span>
              {item.kind === "deterministic_caution" ? (
                <Badge variant="warning" className="mr-2 align-middle">
                  {t("deterministicCaution")}
                </Badge>
              ) : null}
              {item.title ? <strong className="font-semibold">{item.title}: </strong> : null}
              {item.text}
              <CitationChips keys={item.citations?.map((c) => c.key)} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function EducationSection({ education, labels }: { education: EducationPlan | null; labels?: Record<string, string> }) {
  const t = useTranslations("results");
  if (!education) return <p className="text-sm text-muted-foreground">{t("educationEmpty")}</p>;
  const categories = EDUCATION_ORDER.filter((c) => {
    if (!education.show_diet_lifestyle && DIET_LIFESTYLE.includes(c)) return false;
    return (education.sections[c]?.length ?? 0) > 0;
  });
  return (
    <div className="space-y-3">
      {!education.show_diet_lifestyle ? (
        <Alert variant="urgent">
          <Info aria-hidden />
          <AlertDescription className="text-foreground">{education.note || t("dietHidden")}</AlertDescription>
        </Alert>
      ) : null}
      {categories.length ? (
        <Accordion type="multiple" className="rounded-2xl border border-border bg-card px-4 sm:px-5">
          {categories.map((c) => (
            <AccordionItem key={c} value={c}>
              <AccordionTrigger>{labels?.[c] || t(`educationCategories.${c}`)}</AccordionTrigger>
              <AccordionContent>
                <EducationList items={education.sections[c] ?? []} category={c} />
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      ) : (
        <p className="text-sm text-muted-foreground">{t("educationEmpty")}</p>
      )}
    </div>
  );
}

export function FollowUpSection({ view, education }: { view: AnalysisView; education: EducationPlan | null }) {
  const t = useTranslations("results");
  const questions = view.questions_for_clinician.length
    ? view.questions_for_clinician
    : (education?.sections.discuss ?? []).map((d) => d.text);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5">
        <h3 className="flex items-center gap-2 font-semibold">
          <ListChecks className="size-5 text-primary" aria-hidden />
          {t("sections.followUp")}
        </h3>
        {view.follow_up.length ? (
          <ul className="mt-3 space-y-2.5 text-[15px] leading-relaxed">
            {view.follow_up.map((f, i) => (
              <li key={i}>
                {f.text}
                <CitationChips keys={f.evidence_keys} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm text-muted-foreground">{t("followUpEmpty")}</p>
        )}
      </Card>
      {questions.length ? (
        <Card className="p-5">
          <h3 className="flex items-center gap-2 font-semibold">
            <HelpCircle className="size-5 text-primary" aria-hidden />
            {t("sections.questions")}
          </h3>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-[15px] leading-relaxed">
            {questions.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ol>
        </Card>
      ) : null}
    </div>
  );
}

export function OriginalReportCard({ reportId }: { reportId: string }) {
  const t = useTranslations("results.original");
  const tc = useTranslations("common");
  const { open, pending, error } = useOpenOriginal(reportId);
  return (
    <Card className="p-5">
      <p className="text-sm text-muted-foreground">{t("body")}</p>
      <Button variant="outline" className="mt-3" onClick={() => void open()} disabled={pending} data-testid="view-original">
        <ExternalLink aria-hidden />
        {pending ? t("opening") : t("open")}
        <span className="sr-only">{tc("opensInNewTab")}</span>
      </Button>
      {error ? <ErrorState className="mt-3" error={error} /> : null}
    </Card>
  );
}

export function DownloadCard({ reportId, ready }: { reportId: string; ready: boolean }) {
  const t = useTranslations("results.download");
  const [pending, setPending] = useState<"pdf" | "json" | null>(null);
  const [error, setError] = useState<unknown>(null);
  async function download(format: "pdf" | "json") {
    setError(null);
    setPending(format);
    try {
      await api.downloadAnalysis(reportId, format);
    } catch (e) {
      setError(e);
    } finally {
      setPending(null);
    }
  }
  return (
    <Card className="p-5">
      <p className="text-sm text-muted-foreground">{ready ? t("body") : t("notReady")}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => void download("pdf")} disabled={!ready || pending !== null} data-testid="download-pdf">
          {pending === "pdf" ? <Download aria-hidden className="animate-pulse" /> : <FileText aria-hidden />}
          {pending === "pdf" ? t("downloading") : t("pdf")}
        </Button>
        <Button variant="outline" onClick={() => void download("json")} disabled={!ready || pending !== null} data-testid="download-json">
          <FileJson aria-hidden />
          {pending === "json" ? t("downloading") : t("json")}
        </Button>
      </div>
      {error ? <ErrorState className="mt-3" error={error} /> : null}
    </Card>
  );
}

export function FindCareCard({ reportId, safety }: { reportId: string; safety: SafetyAssessment }) {
  const t = useTranslations("results.care");
  const type = safety.facility_search_type ?? "routine";
  const label = type === "emergency" ? t("emergencyCta") : type === "urgent_care" ? t("urgentCta") : t("routineCta");
  return (
    <Card className={cn("p-5", type === "emergency" && "border-emergency/40")}>
      <p className="text-sm text-muted-foreground">{t("body")}</p>
      <Button asChild className="mt-3 h-auto min-h-11 whitespace-normal py-2.5 text-center" variant={type === "emergency" ? "destructive" : "default"}>
        <Link href={`/find-care?type=${type}&report=${encodeURIComponent(reportId)}`} data-testid="find-care-link">
          <MapPin aria-hidden />
          {label}
        </Link>
      </Button>
    </Card>
  );
}

export function AboutAnalysis({
  view,
  safety,
  versions,
  isDemo,
}: {
  view: AnalysisView | null;
  safety: SafetyAssessment;
  versions?: Record<string, string | null>;
  isDemo: boolean;
}) {
  const t = useTranslations("results");
  const mode = view?.generation.mode;
  const limitations = Array.from(new Set([...(view?.limitations ?? []), ...(safety.limitations ?? [])]));
  const missing = Array.from(new Set([...(view?.missing_information ?? []), ...(safety.missing_information ?? [])]));
  const checked = view?.verification.statements_checked;
  const removed = view?.verification.statements_removed ?? 0;
  return (
    <div className="space-y-4" data-testid="about-analysis">
      <div className="flex flex-wrap gap-2">
        {mode === "extractive" ? (
          <Badge variant="info" className="h-auto whitespace-normal py-1" data-testid="extractive-label">
            <BookOpen aria-hidden />
            {t("generation.extractive")}
          </Badge>
        ) : mode === "llm" ? (
          <Badge variant="info" className="h-auto whitespace-normal py-1">
            <BookOpen aria-hidden />
            {t("generation.llm")}
          </Badge>
        ) : null}
        {isDemo || view?.generation.is_demo ? <Badge variant="warning">{t("generation.demo")}</Badge> : null}
      </div>
      {typeof checked === "number" ? (
        <p className="text-sm text-muted-foreground">{t("generation.statementsChecked", { checked, removed })}</p>
      ) : null}
      {view?.verification.requires_professional_review ? (
        <Alert variant="warning">
          <CircleAlert aria-hidden />
          <AlertDescription className="text-foreground">{t("generation.professionalReview")}</AlertDescription>
        </Alert>
      ) : null}
      {view?.generation.translation_unavailable ? (
        <p className="text-sm text-muted-foreground">{t("generation.translationUnavailable")}</p>
      ) : view?.generation.translation_status ? (
        <p className="text-sm text-muted-foreground">{t("generation.translation", { status: view.generation.translation_status.replace(/_/g, " ") })}</p>
      ) : null}

      {missing.length ? (
        <div>
          <h3 className="font-semibold">{t("sections.missing")}</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-foreground/85">
            {missing.map((m, i) => (
              <li key={i}>{m}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div>
        <h3 className="font-semibold">{t("sections.limitations")}</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-foreground/85" data-testid="limitations">
          {limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      </div>
      {versions?.rules ? (
        <p className="text-xs text-muted-foreground">{t("generation.versions", { rules: versions.rules ?? "—", knowledge: versions.knowledge ?? "—" })}</p>
      ) : null}
      <Alert variant="brand" data-testid="prototype-disclaimer">
        <Info aria-hidden />
        <AlertTitle>{t("sections.about")}</AlertTitle>
        <AlertDescription className="text-foreground/85">{t("prototypeDisclaimer")}</AlertDescription>
      </Alert>
    </div>
  );
}
