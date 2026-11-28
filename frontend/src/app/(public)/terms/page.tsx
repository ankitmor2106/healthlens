import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ContentPage, ContentSection } from "@/components/landing/content-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("termsPage");
  return { title: t("title") };
}

const SECTIONS = ["prototype", "noAdvice", "emergency", "accuracy", "use", "changes"] as const;

export default async function TermsPage() {
  const t = await getTranslations("termsPage");
  return (
    <ContentPage title={t("title")} meta={t("updated")} intro={t("intro")}>
      {SECTIONS.map((k) => (
        <ContentSection key={k} id={`terms-${k}`} title={t(`sections.${k}.title`)}>
          <p>{t(`sections.${k}.body`)}</p>
        </ContentSection>
      ))}
    </ContentPage>
  );
}
