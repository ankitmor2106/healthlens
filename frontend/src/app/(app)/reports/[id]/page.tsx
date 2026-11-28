import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { AnalysisView } from "./analysis-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("results");
  return { title: t("title") };
}

export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AnalysisView reportId={id} />;
}
