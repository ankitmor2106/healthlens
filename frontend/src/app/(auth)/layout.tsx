import Link from "next/link";
import { useTranslations } from "next-intl";
import { Logo } from "@/components/brand/logo";
import { LanguageSwitcher } from "@/components/layout/language-switcher";
import { PrototypeNotice } from "@/components/layout/prototype-notice";
import { SkipLink } from "@/components/layout/skip-link";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const t = useTranslations("common");
  const nav = useTranslations("nav");
  return (
    <div className="flex min-h-dvh flex-col bg-[radial-gradient(ellipse_at_top,var(--primary-soft),transparent_60%)]">
      <SkipLink />
      <header className="content-width flex h-16 items-center justify-between px-4 sm:px-6">
        <Link href="/" className="rounded-lg" aria-label={t("appName")}>
          <Logo />
        </Link>
        <LanguageSwitcher />
      </header>
      <main id="main-content" tabIndex={-1} className="flex flex-1 items-start justify-center px-4 pb-10 pt-4 outline-none sm:items-center sm:pt-0">
        <div className="w-full max-w-md">{children}</div>
      </main>
      <footer className="space-y-2 px-4 pb-6 text-center">
        <PrototypeNotice />
        <nav aria-label={nav("terms")} className="flex flex-wrap justify-center gap-x-4 text-xs text-muted-foreground">
          <Link href="/privacy" className="inline-flex min-h-11 items-center hover:text-foreground">
            {nav("privacyPolicy")}
          </Link>
          <Link href="/terms" className="inline-flex min-h-11 items-center hover:text-foreground">
            {nav("terms")}
          </Link>
          <Link href="/medical-limitations" className="inline-flex min-h-11 items-center hover:text-foreground">
            {nav("medicalLimitations")}
          </Link>
        </nav>
      </footer>
    </div>
  );
}
