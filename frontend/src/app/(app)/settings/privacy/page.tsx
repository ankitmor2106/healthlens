import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { PrivacySettingsView } from "./privacy-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("privacySettings");
  return { title: t("title") };
}

export default function PrivacySettingsPage() {
  return <PrivacySettingsView />;
}
