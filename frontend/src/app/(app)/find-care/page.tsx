import type { Metadata } from "next";
import { Suspense } from "react";
import { getTranslations } from "next-intl/server";
import { FindCareView } from "./find-care-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("care");
  return { title: t("title") };
}

export default function FindCarePage() {
  return (
    <Suspense>
      <FindCareView />
    </Suspense>
  );
}
