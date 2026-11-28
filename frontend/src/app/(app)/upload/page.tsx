import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { UploadPageClient } from "./upload-client";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("upload");
  return { title: t("title") };
}

export default function UploadPage() {
  return <UploadPageClient />;
}
