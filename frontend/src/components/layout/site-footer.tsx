import Link from "next/link";
import { useTranslations } from "next-intl";
import { Phone } from "lucide-react";
import { Logo } from "@/components/brand/logo";

export function SiteFooter() {
  const t = useTranslations("footer");
  const nav = useTranslations("nav");
  const year = new Date().getFullYear();
  return (
    <footer className="mt-auto border-t border-border bg-card">
      <div className="content-width grid gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1.5fr_1fr_1fr]">
        <div className="space-y-4">
          <Logo />
          <p className="max-w-sm text-sm text-muted-foreground">{t("tagline")}</p>
          <p className="flex max-w-sm items-start gap-2 rounded-xl border border-border bg-muted/60 p-3 text-xs leading-relaxed text-muted-foreground">
            <Phone className="mt-0.5 size-4 shrink-0 text-emergency-strong" aria-hidden />
            {t("disclaimer")}
          </p>
        </div>
        <nav aria-labelledby="footer-product">
          <h2 id="footer-product" className="text-sm font-semibold">
            {t("product")}
          </h2>
          <ul className="mt-3 space-y-1 text-sm">
            {(
              [
                ["/how-it-works", "howItWorks"],
                ["/about", "about"],
                ["/dashboard", "dashboard"],
              ] as const
            ).map(([href, key]) => (
              <li key={href}>
                <Link href={href} className="inline-flex min-h-11 items-center text-muted-foreground hover:text-foreground">
                  {nav(key)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <nav aria-labelledby="footer-legal">
          <h2 id="footer-legal" className="text-sm font-semibold">
            {t("legal")}
          </h2>
          <ul className="mt-3 space-y-1 text-sm">
            {(
              [
                ["/medical-limitations", "medicalLimitations"],
                ["/privacy", "privacyPolicy"],
                ["/terms", "terms"],
              ] as const
            ).map(([href, key]) => (
              <li key={href}>
                <Link href={href} className="inline-flex min-h-11 items-center text-muted-foreground hover:text-foreground">
                  {nav(key)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
      <div className="border-t border-border">
        <p className="content-width px-4 py-5 text-xs text-muted-foreground sm:px-6">{t("copyright", { year })}</p>
      </div>
    </footer>
  );
}
