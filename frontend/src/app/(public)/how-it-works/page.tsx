import type { Metadata } from "next";
import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { ContentPage, ContentSection } from "@/components/landing/content-page";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import { Button } from "@/components/ui/button";
import type { Urgency } from "@/lib/api/types";
import { getPublicConfigServer } from "@/lib/server-config";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("howItWorks");
  return { title: t("title") };
}

const STEPS = ["upload", "extract", "safety", "evidence", "explain", "verify"] as const;
const STATES: [Urgency, "lower" | "review" | "urgent" | "emergency" | "unable"][] = [
  ["lower_apparent_urgency", "lower"],
  ["non_emergency_review", "review"],
  ["urgent_review", "urgent"],
  ["potential_emergency", "emergency"],
  ["unable_to_assess", "unable"],
];

export default async function HowItWorksPage() {
  const t = await getTranslations("howItWorks");
  const tc = await getTranslations("common");
  const config = await getPublicConfigServer();
  const sizeMb = Math.round(config.max_upload_bytes / (1024 * 1024));
  return (
    <ContentPage title={t("title")} intro={t("intro")}>
      <ol className="space-y-8">
        {STEPS.map((k) => (
          <li key={k}>
            <ContentSection id={`step-${k}`} title={t(`steps.${k}.title`)}>
              <p>{k === "upload" ? t("steps.upload.body", { size: sizeMb, pages: config.max_pdf_pages }) : t(`steps.${k}.body`)}</p>
            </ContentSection>
          </li>
        ))}
      </ol>
      <ContentSection id="urgency" title={t("urgencyTitle")}>
        <p>{t("urgencyIntro")}</p>
        <ul className="mt-4 space-y-3">
          {STATES.map(([u, key]) => (
            <li key={u} className="flex flex-col gap-2 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-start sm:gap-4">
              <UrgencyBadge urgency={u} showState className="shrink-0" />
              <span className="text-sm text-muted-foreground">{t(`urgencyStates.${key}`)}</span>
            </li>
          ))}
        </ul>
      </ContentSection>
      <div>
        <Button asChild size="lg">
          <Link href="/upload">{tc("uploadReport")}</Link>
        </Button>
      </div>
    </ContentPage>
  );
}
