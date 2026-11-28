"use client";

import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/common/page-header";
import { LoadingBlock } from "@/components/common/states";
import { UploadForm } from "@/components/reports/upload-form";
import { usePublicConfig } from "@/lib/hooks/use-public-config";

export function UploadPageClient() {
  const t = useTranslations("upload");
  const { data: config, isLoading } = usePublicConfig();
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title={t("title")}
        description={t("subtitle", {
          size: Math.round((config?.max_upload_bytes ?? 10 * 1024 * 1024) / (1024 * 1024)),
          pages: config?.max_pdf_pages ?? 20,
        })}
      />
      {isLoading ? <LoadingBlock lines={4} /> : <UploadForm config={config} />}
    </div>
  );
}
