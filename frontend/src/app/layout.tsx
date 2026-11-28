import type { Metadata, Viewport } from "next";
import { Inter, Noto_Sans_Devanagari } from "next/font/google";
import { cookies } from "next/headers";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import { AppProviders } from "@/providers/app-providers";
import { REDUCED_MOTION_COOKIE, THEME_BOOT_SCRIPT, THEME_COOKIE } from "@/lib/preferences";
import { cn } from "@/lib/utils";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const devanagari = Noto_Sans_Devanagari({
  subsets: ["devanagari"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-devanagari",
  display: "swap",
});

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("meta");
  return {
    title: { default: t("title"), template: `%s · ${t("title")}` },
    description: t("description"),
    applicationName: t("title"),
    robots: { index: true, follow: true },
  };
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f8fafc" },
    { media: "(prefers-color-scheme: dark)", color: "#0b1120" },
  ],
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const locale = await getLocale();
  const store = await cookies();
  const theme = store.get(THEME_COOKIE)?.value ?? "system";
  const reducedMotion = store.get(REDUCED_MOTION_COOKIE)?.value === "1";

  return (
    <html
      lang={locale}
      className={cn(inter.variable, devanagari.variable, theme === "dark" && "dark")}
      data-theme={theme}
      data-reduced-motion={reducedMotion ? "true" : undefined}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body className="font-sans">
        <NextIntlClientProvider>
          <AppProviders reducedMotion={reducedMotion}>{children}</AppProviders>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
