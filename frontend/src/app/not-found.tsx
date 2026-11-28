import Link from "next/link";
import { useTranslations } from "next-intl";
import { Compass } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  const t = useTranslations("notFound");
  const te = useTranslations("errors");
  return (
    <main id="main-content" className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 text-center">
      <Logo />
      <span className="flex size-14 items-center justify-center rounded-2xl bg-primary-soft text-primary">
        <Compass className="size-7" aria-hidden />
      </span>
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="max-w-md text-muted-foreground">{t("body")}</p>
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        <Button asChild>
          <Link href="/">{te("goHome")}</Link>
        </Button>
        <Button asChild variant="outline">
          <Link href="/dashboard">{te("goDashboard")}</Link>
        </Button>
      </div>
    </main>
  );
}
