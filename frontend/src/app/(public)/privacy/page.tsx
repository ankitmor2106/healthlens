import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ContentPage, ContentSection } from "@/components/landing/content-page";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("privacyPage");
  return { title: t("title") };
}

const SECTIONS = ["collect", "use", "ai", "location", "storage", "rights", "contact"] as const;

export default async function PrivacyPage() {
  const t = await getTranslations("privacyPage");
  return (
    <ContentPage title={t("title")} meta={t("updated")} intro={t("intro")}>
      {SECTIONS.map((k) => (
        <ContentSection key={k} id={`privacy-${k}`} title={t(`sections.${k}.title`)}>
          <p>{t(`sections.${k}.body`)}</p>
        </ContentSection>
      ))}
    </ContentPage>
  );
}
