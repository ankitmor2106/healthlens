"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function ErrorBoundary({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useTranslations("errors");
  const tc = useTranslations("common");
  useEffect(() => {
    // Never log report contents; the digest is enough to correlate with server logs.
    console.error("UI error", error.digest ?? error.name);
  }, [error]);
  return (
    <main id="main-content" className="flex min-h-[60dvh] flex-col items-center justify-center gap-5 px-4 text-center" role="alert">
      <span className="flex size-14 items-center justify-center rounded-2xl bg-emergency-soft text-emergency-strong">
        <AlertTriangle className="size-7" aria-hidden />
      </span>
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="max-w-md text-muted-foreground">{tc("genericError")}</p>
        {error.digest ? <p className="text-xs text-muted-foreground">{tc("correlationId", { id: error.digest })}</p> : null}
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        <Button onClick={reset}>{tc("retry")}</Button>
        <Button asChild variant="outline">
          <Link href="/">{t("goHome")}</Link>
        </Button>
      </div>
    </main>
  );
}
