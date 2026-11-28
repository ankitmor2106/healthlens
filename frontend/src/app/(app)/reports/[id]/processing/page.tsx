import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ProcessingView } from "./processing-view";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("processing");
  return { title: t("title") };
}

export default async function ProcessingPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ProcessingView reportId={id} />;
}
