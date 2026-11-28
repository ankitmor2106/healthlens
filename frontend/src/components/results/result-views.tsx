"use client";

import { Fragment, useState } from "react";
import { useTranslations } from "next-intl";
import { ArrowDown, ArrowUp, Check, ChevronDown, Minus } from "lucide-react";
import type { ViewResult } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { CitationChips } from "./citations";
import { CalculatedBadge, VerificationBadge } from "./verification-badge";

export function ComparisonIndicator({ comparison, label, className }: { comparison: string; label: string; className?: string }) {
  const map: Record<string, { icon: typeof ArrowUp; cls: string }> = {
    above_range: { icon: ArrowUp, cls: "text-warning-strong" },
    below_range: { icon: ArrowDown, cls: "text-warning-strong" },
    within_range: { icon: Check, cls: "text-success-strong" },
  };
  const m = map[comparison] ?? { icon: Minus, cls: "text-muted-foreground" };
  const Icon = m.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 text-sm font-medium", m.cls, className)} data-comparison={comparison}>
      <Icon className="size-4 shrink-0" aria-hidden />
      {label}
    </span>
  );
}

export function isOutside(r: Pick<ViewResult, "comparison">): boolean {
  return r.comparison === "above_range" || r.comparison === "below_range";
}

function ResultDetails({ r }: { r: ViewResult }) {
  const t = useTranslations("results.card");
  return (
    <div className="space-y-3 text-sm leading-relaxed">
      {r.explanation ? (
        <div>
          <h4 className="font-semibold">{t("explanation")}</h4>
          <p className="mt-1 text-foreground/90">
            {r.explanation}
            <CitationChips keys={r.evidence_keys} />
          </p>
        </div>
      ) : null}
      {r.notes?.length ? (
        <div>
          <h4 className="font-semibold">{t("notes")}</h4>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
            {r.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {r.issues?.length ? (
        <div>
          <h4 className="font-semibold">{t("issues")}</h4>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
            {r.issues.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function hasDetails(r: ViewResult): boolean {
  return Boolean(r.explanation || r.notes?.length || r.issues?.length);
}

/** Mobile card for a single result: original value, reference interval, verification. */
export function ResultCard({ result: r }: { result: ViewResult }) {
  const t = useTranslations("results.card");
  const tc = useTranslations("common");
  const [open, setOpen] = useState(false);
  const detailsId = `result-details-${r.id ?? r.name}`;
  const printedDiffers = r.original_name && r.original_name.trim().toLowerCase() !== r.name.trim().toLowerCase();
  return (
    <article
      className={cn(
        "rounded-2xl border border-border bg-card p-4 shadow-soft",
        isOutside(r) && "border-l-4 border-l-warning",
        r.verification_status === "excluded" && "opacity-75",
      )}
      data-testid="result-card"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold leading-snug">{r.name}</h3>
          {printedDiffers ? <p className="mt-0.5 text-xs text-muted-foreground">{t("printedAs", { name: r.original_name })}</p> : null}
        </div>
        <VerificationBadge status={r.verification_status} />
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-3">
        <div>
          <dt className="text-xs font-medium text-muted-foreground">{t("value")}</dt>
          <dd className="mt-0.5 text-lg font-semibold tabular-nums">
            {r.value}
            {r.unit ? <span className="ml-1 text-sm font-normal text-muted-foreground">{r.unit}</span> : null}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted-foreground">{t("reference")}</dt>
          <dd className="mt-0.5 text-sm tabular-nums">{r.reference_interval || "—"}</dd>
        </div>
      </dl>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        <ComparisonIndicator comparison={r.comparison} label={r.comparison_label} />
        {r.is_calculated ? <CalculatedBadge /> : null}
        {r.lab_flag ? <span className="text-xs text-muted-foreground">{t("labFlag", { flag: r.lab_flag })}</span> : null}
        {r.page_number ? <span className="text-xs text-muted-foreground">{t("page", { page: r.page_number })}</span> : null}
      </div>
      {hasDetails(r) ? (
        <>
          <button
            type="button"
            className="mt-3 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary"
            aria-expanded={open}
            aria-controls={detailsId}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? tc("hideDetails") : tc("showDetails")}
            <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden />
          </button>
          <div id={detailsId} hidden={!open} className="mt-1 border-t border-border pt-3">
            <ResultDetails r={r} />
          </div>
        </>
      ) : null}
    </article>
  );
}

/** Desktop table with expandable rows for explanations and verification notes. */
export function ResultsTable({ results }: { results: ViewResult[] }) {
  const t = useTranslations("results.table");
  const tc = useTranslations("common");
  const tCard = useTranslations("results.card");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const toggle = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div className="relative overflow-x-auto rounded-2xl border border-border bg-card shadow-soft">
      <table className="w-full min-w-[720px] border-collapse text-sm" data-testid="results-table">
        <caption className="sr-only">{t("caption")}</caption>
        <thead>
          <tr className="border-b border-border bg-muted/60 text-left text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            <th scope="col" className="px-4 py-3">
              {t("test")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("value")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("reference")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("comparison")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("verification")}
            </th>
            <th scope="col" className="px-4 py-3 text-right">
              <span className="sr-only">{tc("showDetails")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((r, idx) => {
            const key = r.id ?? `${r.name}-${idx}`;
            const isOpen = expanded.has(key);
            const detailsId = `row-details-${key}`;
            const printedDiffers = r.original_name && r.original_name.trim().toLowerCase() !== r.name.trim().toLowerCase();
            return (
              <Fragment key={key}>
                <tr
                  className={cn("border-b border-border align-top last:border-b-0", isOutside(r) && "bg-warning-soft/40")}
                  data-testid="result-row"
                >
                  <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                    <span className="block">{r.name}</span>
                    {printedDiffers ? (
                      <span className="mt-0.5 block text-xs font-normal text-muted-foreground">{tCard("printedAs", { name: r.original_name })}</span>
                    ) : null}
                    {r.is_calculated ? <CalculatedBadge className="mt-1.5" /> : null}
                  </th>
                  <td className="px-4 py-3.5 tabular-nums">
                    <span className="font-semibold">{r.value}</span>
                    {r.unit ? <span className="ml-1 text-muted-foreground">{r.unit}</span> : null}
                    {r.page_number ? <span className="mt-0.5 block text-xs text-muted-foreground">{tCard("page", { page: r.page_number })}</span> : null}
                  </td>
                  <td className="px-4 py-3.5 tabular-nums">{r.reference_interval || <span className="text-muted-foreground">{t("noReference")}</span>}</td>
                  <td className="px-4 py-3.5">
                    <ComparisonIndicator comparison={r.comparison} label={r.comparison_label} />
                  </td>
                  <td className="px-4 py-3.5">
                    <VerificationBadge status={r.verification_status} />
                  </td>
                  <td className="px-2 py-2 text-right">
                    {hasDetails(r) ? (
                      <button
                        type="button"
                        onClick={() => toggle(key)}
                        aria-expanded={isOpen}
                        aria-controls={detailsId}
                        className="tap-target inline-flex items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground"
                      >
                        <ChevronDown className={cn("size-5 transition-transform", isOpen && "rotate-180")} aria-hidden />
                        <span className="sr-only">
                          {isOpen ? tc("hideDetails") : tc("showDetails")}: {r.name}
                        </span>
                      </button>
                    ) : null}
                  </td>
                </tr>
                {hasDetails(r) ? (
                  <tr id={detailsId} hidden={!isOpen} className="border-b border-border bg-muted/30">
                    <td colSpan={6} className="px-4 py-4">
                      <ResultDetails r={r} />
                    </td>
                  </tr>
                ) : null}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
