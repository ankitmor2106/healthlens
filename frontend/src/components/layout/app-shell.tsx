"use client";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronsLeft, ChevronsRight, LogOut, MoreHorizontal, UserRound } from "lucide-react";
import { Logo, LogoMark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetClose, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { api } from "@/lib/api/endpoints";
import { hardNavigate } from "@/lib/navigation";
import { useSession } from "@/lib/hooks/use-session";
import { cn } from "@/lib/utils";
import { LanguageSwitcher } from "./language-switcher";
import { PrototypeNotice } from "./prototype-notice";
import { SkipLink } from "./skip-link";
import { isActive, PRIMARY_NAV, SECONDARY_NAV, type NavItem } from "./nav-items";

const SIDEBAR_KEY = "hl_sidebar_collapsed";
const SIDEBAR_EVENT = "hl-sidebar-change";

/** Sidebar preference in localStorage, read via useSyncExternalStore (null = breakpoint default). */
function subscribeSidebar(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(SIDEBAR_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(SIDEBAR_EVENT, onChange);
  };
}
function readSidebar(): boolean | null {
  try {
    const v = window.localStorage.getItem(SIDEBAR_KEY);
    return v === "1" ? true : v === "0" ? false : null;
  } catch {
    return null;
  }
}
function writeSidebar(collapsed: boolean) {
  try {
    window.localStorage.setItem(SIDEBAR_KEY, collapsed ? "1" : "0");
  } catch {
    /* storage unavailable */
  }
  window.dispatchEvent(new Event(SIDEBAR_EVENT));
}

async function signOut(clear: () => void) {
  try {
    await api.logout();
  } catch {
    // Cookies are cleared server-side even if the token was already invalid.
  }
  clear();
  hardNavigate("/login");
}

function SidebarLink({ item, pathname, label }: { item: NavItem; pathname: string; label: string }) {
  const active = isActive(pathname, item);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      title={label}
      className={cn(
        "group relative flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
        active && "bg-primary-soft text-primary-soft-foreground hover:bg-primary-soft",
      )}
    >
      <Icon className={cn("size-5 shrink-0", active ? "text-primary" : "text-muted-foreground group-hover:text-foreground")} aria-hidden />
      <span className="nav-label truncate">{label}</span>
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const t = useTranslations("nav");
  const tc = useTranslations("common");
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const { data: user } = useSession();
  const isAdmin = user?.role === "admin";
  const collapsed = useSyncExternalStore(subscribeSidebar, readSidebar, () => null);

  function toggleSidebar() {
    const isDesktop = window.matchMedia("(min-width: 1024px)").matches;
    const current = collapsed ?? !isDesktop;
    writeSidebar(!current);
  }

  const secondary = SECONDARY_NAV.filter((i) => !i.adminOnly || isAdmin);
  const bottomPrimary = PRIMARY_NAV.slice(0, 4);
  const moreItems = [PRIMARY_NAV[4], ...secondary];
  const moreActive = moreItems.some((i) => isActive(pathname, i));
  const clearCache = () => queryClient.clear();

  return (
    <div className="flex min-h-dvh flex-col">
      <SkipLink />
      <div className="flex flex-1">
        {/* Sidebar: tablet icon rail / desktop expanded, collapsible */}
        <div
          className="app-sidebar sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-border bg-card transition-[width] duration-200 md:flex"
          data-collapsed={collapsed === null ? undefined : String(collapsed)}
        >
          <div className="flex h-16 items-center gap-2 border-b border-border px-4">
            <Link href="/dashboard" className="flex min-w-0 items-center gap-2.5 rounded-lg" aria-label={tc("appName")}>
              <LogoMark className="shrink-0" />
              <span className="nav-label truncate text-[17px] font-semibold tracking-tight">
                HealthLens <span className="text-primary">AI</span>
              </span>
            </Link>
          </div>
          <nav className="flex flex-1 flex-col gap-6 overflow-y-auto p-3" aria-label={t("primary")}>
            <ul className="flex flex-col gap-1">
              {PRIMARY_NAV.map((item) => (
                <li key={item.href}>
                  <SidebarLink item={item} pathname={pathname} label={t(item.key)} />
                </li>
              ))}
            </ul>
            <ul className="flex flex-col gap-1 border-t border-border pt-4">
              {secondary.map((item) => (
                <li key={item.href}>
                  <SidebarLink item={item} pathname={pathname} label={t(item.key)} />
                </li>
              ))}
            </ul>
          </nav>
          <div className="space-y-2 border-t border-border p-3">
            <p className="nav-expanded-only rounded-lg bg-muted/70 px-3 py-2 text-[11px] leading-snug text-muted-foreground">
              {tc("researchNoticeLong")}
            </p>
            <Button
              variant="ghost"
              size="sm"
              onClick={toggleSidebar}
              className="w-full justify-start gap-3 px-3 text-muted-foreground"
              aria-label={collapsed ? t("expandSidebar") : t("collapseSidebar")}
              data-testid="sidebar-toggle"
            >
              {collapsed ? <ChevronsRight className="size-5" aria-hidden /> : <ChevronsLeft className="size-5" aria-hidden />}
              <span className="nav-label">{collapsed ? t("expandSidebar") : t("collapseSidebar")}</span>
            </Button>
          </div>
        </div>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/80">
            <div className="border-b border-border/60 bg-primary-soft/50 px-4 py-1.5">
              <PrototypeNotice />
            </div>
            <div className="flex h-14 items-center gap-2 px-4 sm:px-6 lg:px-8">
              <Link href="/dashboard" className="rounded-lg md:hidden" aria-label={tc("appName")}>
                <Logo textClassName="text-base" />
              </Link>
              <div className="ml-auto flex items-center gap-1">
                <LanguageSwitcher />
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" aria-label={t("account")} data-testid="account-menu">
                      <span className="flex size-9 items-center justify-center rounded-full bg-primary-soft text-primary">
                        <UserRound className="size-5" aria-hidden />
                      </span>
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="w-60">
                    {user?.email ? <DropdownMenuLabel className="truncate">{user.email}</DropdownMenuLabel> : null}
                    {secondary.map((item) => (
                      <DropdownMenuItem key={item.href} asChild>
                        <Link href={item.href}>
                          <item.icon aria-hidden />
                          {t(item.key)}
                        </Link>
                      </DropdownMenuItem>
                    ))}
                    <DropdownMenuSeparator />
                    <DropdownMenuItem onSelect={() => void signOut(clearCache)} data-testid="sign-out">
                      <LogOut aria-hidden />
                      {tc("signOut")}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </div>
          </header>

          <main id="main-content" tabIndex={-1} className="flex-1 px-4 pb-28 pt-6 outline-none sm:px-6 md:pb-12 lg:px-8 lg:pt-8">
            <div className="content-width">{children}</div>
          </main>
        </div>
      </div>

      {/* Mobile bottom navigation */}
      <nav
        aria-label={t("mobile")}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-card/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
        data-testid="mobile-nav"
      >
        <ul className="mx-auto grid max-w-lg grid-cols-5">
          {bottomPrimary.map((item) => {
            const active = isActive(pathname, item);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex min-h-16 flex-col items-center justify-center gap-1 px-1 text-[11px] font-medium leading-tight text-muted-foreground",
                    active && "text-primary",
                  )}
                >
                  <item.icon className="size-[22px]" aria-hidden />
                  <span className="max-w-full truncate">{t(item.key)}</span>
                </Link>
              </li>
            );
          })}
          <li>
            <Sheet>
              <SheetTrigger asChild>
                <button
                  type="button"
                  className={cn(
                    "flex min-h-16 w-full flex-col items-center justify-center gap-1 px-1 text-[11px] font-medium leading-tight text-muted-foreground",
                    moreActive && "text-primary",
                  )}
                  data-testid="mobile-more"
                >
                  <MoreHorizontal className="size-[22px]" aria-hidden />
                  <span>{t("more")}</span>
                </button>
              </SheetTrigger>
              <SheetContent side="bottom" closeLabel={tc("close")} aria-describedby={undefined}>
                <SheetTitle>{t("menuTitle")}</SheetTitle>
                <ul className="flex flex-col gap-1">
                  {moreItems.map((item) => (
                    <li key={item.href}>
                      <SheetClose asChild>
                        <Link
                          href={item.href}
                          aria-current={isActive(pathname, item) ? "page" : undefined}
                          className="flex min-h-12 items-center gap-3 rounded-xl px-3 font-medium hover:bg-muted aria-[current=page]:bg-primary-soft aria-[current=page]:text-primary-soft-foreground"
                        >
                          <item.icon className="size-5 text-muted-foreground" aria-hidden />
                          {t(item.key)}
                        </Link>
                      </SheetClose>
                    </li>
                  ))}
                  <li className="mt-2 border-t border-border pt-2">
                    <button
                      type="button"
                      onClick={() => void signOut(clearCache)}
                      className="flex min-h-12 w-full items-center gap-3 rounded-xl px-3 font-medium hover:bg-muted"
                    >
                      <LogOut className="size-5 text-muted-foreground" aria-hidden />
                      {tc("signOut")}
                    </button>
                  </li>
                </ul>
                <PrototypeNotice className="justify-start pt-2" />
              </SheetContent>
            </Sheet>
          </li>
        </ul>
      </nav>
    </div>
  );
}
