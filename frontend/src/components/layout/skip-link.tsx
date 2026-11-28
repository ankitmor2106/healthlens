import { useTranslations } from "next-intl";

export function SkipLink({ targetId = "main-content" }: { targetId?: string }) {
  const t = useTranslations("common");
  return (
    <a
      href={`#${targetId}`}
      className="sr-only z-[100] rounded-lg bg-primary font-semibold text-primary-foreground focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:px-4 focus:py-3 focus:shadow-lg"
    >
      {t("skipToContent")}
    </a>
  );
}
