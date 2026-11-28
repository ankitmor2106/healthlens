import { useTranslations } from "next-intl";
import Link from "next/link";
import { FlaskConical } from "lucide-react";
import { cn } from "@/lib/utils";

/** Small, persistent research-prototype notice shown across the app shell. */
export function PrototypeNotice({ className }: { className?: string }) {
  const t = useTranslations("common");
  return (
    <p role="note" className={cn("flex items-center justify-center gap-1.5 text-center text-xs font-medium text-muted-foreground", className)}>
      <FlaskConical className="size-3.5 shrink-0 text-primary" aria-hidden />
      <Link href="/medical-limitations" className="underline-offset-2 hover:text-foreground hover:underline">
        {t("researchNotice")}
      </Link>
    </p>
  );
}
