import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CheckCircle2 } from "lucide-react";
import { ContentPage, ContentSection } from "@/components/landing/content-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("about");
  return { title: t("title") };
}

export default async function AboutPage() {
  const t = await getTranslations("about");
  return (
    <ContentPage title={t("title")} intro={t("intro")}>
      <ContentSection id="mission" title={t("missionTitle")}>
        <p>{t("missionBody")}</p>
      </ContentSection>
      <ContentSection id="principles" title={t("principlesTitle")}>
        <ul className="space-y-3">
          {(["safety", "evidence", "honesty", "privacy"] as const).map((k) => (
            <li key={k} className="flex gap-3">
              <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
              <span>{t(`principles.${k}`)}</span>
            </li>
          ))}
        </ul>
      </ContentSection>
      <ContentSection id="status" title={t("statusTitle")}>
        <p className="rounded-xl border border-warning/35 bg-warning-soft p-4">{t("statusBody")}</p>
      </ContentSection>
    </ContentPage>
  );
}
