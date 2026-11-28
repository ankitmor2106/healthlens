import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { AlertTriangle, Phone } from "lucide-react";
import { ContentPage, ContentSection } from "@/components/landing/content-page";
import { Button } from "@/components/ui/button";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("limitationsPage");
  return { title: t("title") };
}

const ITEMS = ["notDevice", "rules", "extraction", "reference", "context", "normal", "children", "tests", "translation"] as const;

export default async function MedicalLimitationsPage() {
  const t = await getTranslations("limitationsPage");
  const tc = await getTranslations("common");
  return (
    <ContentPage title={t("title")} intro={t("intro")}>
      <ul className="space-y-3">
        {ITEMS.map((k) => (
          <li key={k} className="flex gap-3 rounded-xl border border-border bg-card p-4 text-[15px] leading-relaxed">
            <AlertTriangle className="mt-0.5 size-5 shrink-0 text-warning-strong" aria-hidden />
            <span>{t(`items.${k}`)}</span>
          </li>
        ))}
      </ul>
      <ContentSection id="emergency" title={t("emergencyTitle")}>
        <div className="rounded-2xl border-2 border-emergency/40 bg-emergency-soft p-5">
          <p className="font-medium">{t("emergencyBody")}</p>
          <Button asChild variant="destructive" size="lg" className="mt-4">
            <a href="tel:112">
              <Phone aria-hidden />
              {tc("callEmergency", { number: "112" })}
            </a>
          </Button>
        </div>
      </ContentSection>
    </ContentPage>
  );
}
