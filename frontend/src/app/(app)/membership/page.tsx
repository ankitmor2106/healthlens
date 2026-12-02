import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { AccountPlansSection } from "./account-plans-section";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("profile.plans");
  return { title: t("title") };
}

export default function MembershipPage() {
  return (
    <div className="mx-auto max-w-5xl">
      <AccountPlansSection />
    </div>
  );
}
