"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { BadgeCheck, ExternalLink, ShieldCheck } from "lucide-react";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import type { Citation } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

interface CitationCtx {
  citations: Map<string, Citation>;
  open: string[];
  setOpen: (keys: string[]) => void;
  reveal: (key: string) => void;
}

const Ctx = createContext<CitationCtx | null>(null);

export function citationAnchorId(key: string): string {
  return `citation-${key}`;
}

export function CitationProvider({ citations, children }: { citations: Citation[]; children: React.ReactNode }) {
  const [open, setOpen] = useState<string[]>([]);
  const map = useMemo(() => new Map(citations.map((c) => [c.key, c])), [citations]);
  const reveal = useCallback((key: string) => {
    setOpen((prev) => (prev.includes(key) ? prev : [...prev, key]));
    // Wait for the accordion to render the expanded item, then scroll + focus it.
    requestAnimationFrame(() => {
      const el = document.getElementById(citationAnchorId(key));
      if (!el) return;
      const reduce =
        document.documentElement.dataset.reducedMotion === "true" || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
      el.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
    });
  }, []);
  const value = useMemo(() => ({ citations: map, open, setOpen, reveal }), [map, open, reveal]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Small superscript chips that link a statement to its sources. */
export function CitationChips({ keys, className }: { keys: string[] | undefined; className?: string }) {
  const ctx = useContext(Ctx);
  const t = useTranslations("citations");
  if (!keys?.length) return null;
  const unique = Array.from(new Set(keys));
  return (
    <sup className={cn("ml-0.5 inline-flex flex-wrap gap-0.5 align-super", className)}>
      {unique.map((key) => {
        const c = ctx?.citations.get(key);
        const label = c ? `${t("chipLabel", { key })}: ${c.title} — ${c.organization}` : t("missing", { key });
        return (
          <button
            key={key}
            type="button"
            onClick={() => ctx?.reveal(key)}
            disabled={!c}
            aria-label={label}
            title={label}
            data-testid="citation-chip"
            className="inline-flex min-h-6 min-w-6 items-center justify-center rounded-md border border-brand/30 bg-primary-soft px-1 text-[10px] font-semibold leading-none text-primary-soft-foreground transition-colors hover:bg-primary hover:text-primary-foreground focus-visible:outline-2 focus-visible:outline-offset-1 disabled:opacity-50"
          >
            {key}
          </button>
        );
      })}
    </sup>
  );
}

export function ReviewStatusBadge({ status }: { status: string }) {
  const t = useTranslations("citations");
  if (status === "clinician_approved") {
    return (
      <Badge variant="success">
        <BadgeCheck aria-hidden />
        {t("clinicianApproved")}
      </Badge>
    );
  }
  return (
    <Badge variant="neutral">
      <ShieldCheck aria-hidden />
      {t("sourceVerified")}
    </Badge>
  );
}

/** Numbered source list. Expands and scrolls into view when a chip is activated. */
export function CitationsList() {
  const ctx = useContext(Ctx);
  const t = useTranslations("citations");
  const tc = useTranslations("common");
  const locale = useLocale();
  if (!ctx) return null;
  const items = Array.from(ctx.citations.values());
  if (!items.length) return <p className="text-sm text-muted-foreground">{t("none")}</p>;
  return (
    <Accordion type="multiple" value={ctx.open} onValueChange={ctx.setOpen} className="rounded-xl border border-border bg-card px-4">
      {items.map((c) => (
        <AccordionItem key={c.key} value={c.key} id={citationAnchorId(c.key)} className="scroll-mt-28">
          <AccordionTrigger className="items-start py-3.5">
            <span className="flex min-w-0 items-start gap-3">
              <span className="mt-0.5 inline-flex min-w-8 items-center justify-center rounded-md bg-primary-soft px-1.5 py-0.5 text-xs font-semibold text-primary-soft-foreground">
                {c.key}
              </span>
              <span className="min-w-0">
                <span className="block font-semibold leading-snug">{c.title}</span>
                <span className="mt-0.5 block text-sm font-normal text-muted-foreground">{c.organization}</span>
              </span>
            </span>
          </AccordionTrigger>
          <AccordionContent className="space-y-3 pl-11">
            <div className="flex flex-wrap gap-2">
              <ReviewStatusBadge status={c.review_status} />
              {c.evidence_category ? <Badge variant="outline">{t("category", { category: c.evidence_category.replace(/_/g, " ") })}</Badge> : null}
            </div>
            {c.section ? <p className="text-sm text-muted-foreground">{t("section", { section: c.section })}</p> : null}
            {c.excerpt ? (
              <blockquote className="whitespace-pre-line border-l-2 border-brand/40 pl-3 text-sm leading-relaxed text-foreground/90">
                <span className="sr-only">{t("excerpt")}: </span>
                {c.excerpt}
              </blockquote>
            ) : null}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              {c.last_reviewed ? <span className="text-muted-foreground">{t("lastReviewed", { date: formatDate(c.last_reviewed, locale) })}</span> : null}
              {c.url ? (
                <a
                  href={c.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-11 items-center gap-1.5 font-medium text-primary underline-offset-4 hover:underline"
                >
                  {t("openSource")}
                  <ExternalLink className="size-4" aria-hidden />
                  <span className="sr-only">{tc("opensInNewTab")}</span>
                </a>
              ) : null}
            </div>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}
