import type { Metadata } from "next";
import { Suspense } from "react";
import { getTranslations } from "next-intl/server";
import { ReportsHistory } from "./reports-history";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("history");
  return { title: t("title") };
}

export default function ReportsPage() {
  return (
    <Suspense>
      <ReportsHistory />
    </Suspense>
  );
}
