"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { LayoutDashboard, Menu } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger, SheetClose } from "@/components/ui/sheet";
import { LanguageSwitcher } from "./language-switcher";
import { hasSessionHint } from "@/lib/hooks/use-session";
import { useMounted } from "@/lib/hooks/use-mounted";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/how-it-works", key: "howItWorks" },
  { href: "/about", key: "about" },
  { href: "/medical-limitations", key: "medicalLimitations" },
] as const;

export function PublicHeader() {
  const t = useTranslations("nav");
  const tc = useTranslations("common");
  const pathname = usePathname();
  const mounted = useMounted();
  const signedIn = mounted && hasSessionHint();

  return (
    <header className="sticky top-0 z-40 border-b border-border/70 bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/75">
      <div className="content-width flex h-16 items-center gap-3 px-4 sm:px-6">
        <Link href="/" className="rounded-lg focus-visible:outline-3" aria-label={tc("appName")}>
          <Logo />
        </Link>
        <nav aria-label={t("primary")} className="ml-6 hidden md:block">
          <ul className="flex items-center gap-1">
            {LINKS.map((l) => (
              <li key={l.href}>
                <Link
                  href={l.href}
                  aria-current={pathname === l.href ? "page" : undefined}
                  className={cn(
                    "inline-flex min-h-11 items-center rounded-lg px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                    pathname === l.href && "text-foreground",
                  )}
                >
                  {t(l.key)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-1 sm:gap-2">
          <LanguageSwitcher />
          {signedIn ? (
            <Button asChild size="sm" className="hidden sm:inline-flex">
              <Link href="/dashboard">
                <LayoutDashboard aria-hidden />
                {t("dashboard")}
              </Link>
            </Button>
          ) : (
            <>
              <Button asChild variant="ghost" size="sm" className="hidden sm:inline-flex">
                <Link href="/login">{tc("signIn")}</Link>
              </Button>
              <Button asChild size="sm" className="hidden sm:inline-flex">
                <Link href="/register">{tc("getStarted")}</Link>
              </Button>
            </>
          )}
          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden" aria-label={t("openMenu")}>
                <Menu className="size-5" aria-hidden />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" closeLabel={tc("close")} aria-describedby={undefined}>
              <SheetTitle>{t("menuTitle")}</SheetTitle>
              <nav aria-label={t("mobile")}>
                <ul className="flex flex-col gap-1">
                  {LINKS.map((l) => (
                    <li key={l.href}>
                      <SheetClose asChild>
                        <Link href={l.href} className="flex min-h-12 items-center rounded-lg px-3 font-medium hover:bg-muted">
                          {t(l.key)}
                        </Link>
                      </SheetClose>
                    </li>
                  ))}
                </ul>
              </nav>
              <div className="mt-2 flex flex-col gap-2 border-t border-border pt-4">
                {signedIn ? (
                  <SheetClose asChild>
                    <Button asChild>
                      <Link href="/dashboard">{t("dashboard")}</Link>
                    </Button>
                  </SheetClose>
                ) : (
                  <>
                    <SheetClose asChild>
                      <Button asChild>
                        <Link href="/register">{tc("getStarted")}</Link>
                      </Button>
                    </SheetClose>
                    <SheetClose asChild>
                      <Button asChild variant="outline">
                        <Link href="/login">{tc("signIn")}</Link>
                      </Button>
                    </SheetClose>
                  </>
                )}
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
