import Link from "next/link";
import { getTranslations } from "next-intl/server";
import {
  ArrowRight,
  BookOpenCheck,
  FileSearch,
  FileText,
  Languages,
  Lock,
  MapPin,
  MessageSquareQuote,
  Phone,
  ScanText,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Stethoscope,
} from "lucide-react";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { HeroPreview } from "@/components/landing/hero-preview";

const STEPS = [
  { key: "read", icon: ScanText },
  { key: "safety", icon: ShieldAlert },
  { key: "evidence", icon: FileSearch },
  { key: "explain", icon: BookOpenCheck },
] as const;

const PRIVACY = [
  { key: "encrypted", icon: Lock },
  { key: "noTraining", icon: ShieldCheck },
  { key: "safety", icon: Phone },
  { key: "honest", icon: MessageSquareQuote },
] as const;

const FAQ = ["diagnosis", "accuracy", "emergency", "privacy", "languages", "cost"] as const;

export default async function LandingPage() {
  const t = await getTranslations("landing");
  const tf = await getTranslations("faq");

  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-border/70 bg-[radial-gradient(ellipse_at_top_left,var(--primary-soft),transparent_55%)]">
        <div className="content-width grid items-center gap-12 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-[1.1fr_0.9fr] lg:py-24">
          <div className="space-y-6">
            <p className="inline-flex items-center gap-2 rounded-full border border-brand/25 bg-card px-3 py-1 text-xs font-medium text-primary shadow-soft">
              <Languages className="size-3.5" aria-hidden />
              {t("heroEyebrow")}
            </p>
            <h1 className="text-balance text-4xl font-semibold leading-[1.1] tracking-tight sm:text-5xl lg:text-[3.4rem]">{t("heroTitle")}</h1>
            <p className="prose-width text-lg leading-relaxed text-muted-foreground">{t("heroSubtitle")}</p>
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg">
                <Link href="/upload">
                  <FileText aria-hidden />
                  {t("heroPrimary")}
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link href="/how-it-works">
                  {t("heroSecondary")}
                  <ArrowRight aria-hidden />
                </Link>
              </Button>
            </div>
            <p className="text-sm text-muted-foreground">{t("heroNote")}</p>
          </div>
          <HeroPreview />
        </div>
      </section>

      {/* Supported tests */}
      <section aria-labelledby="supported-title" className="border-b border-border/70 bg-card">
        <div className="content-width flex flex-col gap-3 px-4 py-8 sm:px-6 md:flex-row md:items-center md:gap-8">
          <h2 id="supported-title" className="flex shrink-0 items-center gap-2 text-sm font-semibold">
            <Stethoscope className="size-4 text-primary" aria-hidden />
            {t("supportedTitle")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("supportedBody")}</p>
        </div>
      </section>

      {/* How it works */}
      <section aria-labelledby="how-title" className="content-width px-4 py-16 sm:px-6 sm:py-20">
        <div className="max-w-2xl space-y-3">
          <h2 id="how-title" className="text-3xl font-semibold tracking-tight">
            {t("howTitle")}
          </h2>
          <p className="text-muted-foreground">{t("howSubtitle")}</p>
        </div>
        <ol className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(({ key, icon: Icon }, i) => (
            <li key={key} className="relative rounded-2xl border border-border bg-card p-6 shadow-card">
              <span className="flex size-11 items-center justify-center rounded-xl bg-primary-soft text-primary">
                <Icon className="size-5" aria-hidden />
              </span>
              <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{i + 1}</p>
              <h3 className="mt-1 text-lg font-semibold">{t(`howSteps.${key}.title`)}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{t(`howSteps.${key}.body`)}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Evidence-grounded AI */}
      <section aria-labelledby="evidence-title" className="border-y border-border/70 bg-card">
        <div className="content-width grid gap-10 px-4 py-16 sm:px-6 sm:py-20 lg:grid-cols-2 lg:items-center">
          <div className="space-y-4">
            <span className="inline-flex size-11 items-center justify-center rounded-xl bg-primary-soft text-primary">
              <Sparkles className="size-5" aria-hidden />
            </span>
            <h2 id="evidence-title" className="text-3xl font-semibold tracking-tight">
              {t("evidenceTitle")}
            </h2>
            <p className="prose-width leading-relaxed text-muted-foreground">{t("evidenceBody")}</p>
          </div>
          <ul className="space-y-3">
            {(["citations", "review", "fallback"] as const).map((k) => (
              <li key={k} className="flex gap-3 rounded-2xl border border-border bg-background p-5">
                <BookOpenCheck className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
                <span className="text-[15px] leading-relaxed">{t(`evidencePoints.${k}`)}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Privacy & safety */}
      <section aria-labelledby="privacy-title" className="content-width px-4 py-16 sm:px-6 sm:py-20">
        <h2 id="privacy-title" className="text-3xl font-semibold tracking-tight">
          {t("privacyTitle")}
        </h2>
        <ul className="mt-10 grid gap-4 sm:grid-cols-2">
          {PRIVACY.map(({ key, icon: Icon }) => (
            <li key={key} className="flex gap-4 rounded-2xl border border-border bg-card p-6 shadow-card">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
                <Icon className="size-5" aria-hidden />
              </span>
              <div>
                <h3 className="font-semibold">{t(`privacyPoints.${key}.title`)}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{t(`privacyPoints.${key}.body`)}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {/* Healthcare discovery */}
      <section aria-labelledby="care-title" className="content-width px-4 pb-16 sm:px-6 sm:pb-20">
        <div className="grid gap-6 rounded-3xl border border-brand/20 bg-primary-soft p-6 sm:p-10 md:grid-cols-[auto_1fr] md:items-start">
          <span className="flex size-12 items-center justify-center rounded-2xl bg-card text-primary shadow-soft">
            <MapPin className="size-6" aria-hidden />
          </span>
          <div className="space-y-3">
            <h2 id="care-title" className="text-2xl font-semibold tracking-tight">
              {t("careTitle")}
            </h2>
            <p className="prose-width leading-relaxed text-foreground/85">{t("careBody")}</p>
            <p className="flex items-start gap-2 text-sm font-medium text-foreground">
              <Phone className="mt-0.5 size-4 shrink-0 text-emergency-strong" aria-hidden />
              {t("careNote")}
            </p>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section aria-labelledby="faq-title" className="border-t border-border/70 bg-card">
        <div className="mx-auto max-w-3xl px-4 py-16 sm:px-6 sm:py-20">
          <h2 id="faq-title" className="text-3xl font-semibold tracking-tight">
            {t("faqTitle")}
          </h2>
          <Accordion type="single" collapsible className="mt-8">
            {FAQ.map((k) => (
              <AccordionItem key={k} value={k}>
                <AccordionTrigger>{tf(`items.${k}.q`)}</AccordionTrigger>
                <AccordionContent className="text-[15px] leading-relaxed text-muted-foreground">{tf(`items.${k}.a`)}</AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        </div>
      </section>

      {/* CTA */}
      <section aria-labelledby="cta-title" className="content-width px-4 py-16 sm:px-6">
        <div className="flex flex-col items-start gap-6 rounded-3xl bg-primary p-8 text-primary-foreground sm:p-12 md:flex-row md:items-center md:justify-between">
          <div className="space-y-2">
            <h2 id="cta-title" className="text-2xl font-semibold tracking-tight sm:text-3xl">
              {t("ctaTitle")}
            </h2>
            <p className="max-w-xl text-primary-foreground/90">{t("ctaBody")}</p>
          </div>
          <Button asChild size="lg" className="bg-card text-primary hover:bg-card/90">
            <Link href="/register">
              {t("ctaButton")}
              <ArrowRight aria-hidden />
            </Link>
          </Button>
        </div>
      </section>
    </>
  );
}
