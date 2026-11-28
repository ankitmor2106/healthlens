import type { ReactElement, ReactNode } from "react";
import { render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import en from "../../messages/en.json";
import hi from "../../messages/hi.json";

export const messages = { en, hi };

export function makeClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
}

export function Providers({ children, locale = "en", client }: { children: ReactNode; locale?: "en" | "hi"; client?: QueryClient }) {
  return (
    <QueryClientProvider client={client ?? makeClient()}>
      <NextIntlClientProvider locale={locale} messages={messages[locale]} timeZone="Asia/Kolkata">
        {children}
      </NextIntlClientProvider>
    </QueryClientProvider>
  );
}

export function renderWithProviders(ui: ReactElement, opts: { locale?: "en" | "hi"; client?: QueryClient } = {}) {
  const client = opts.client ?? makeClient();
  return { client, ...render(<Providers locale={opts.locale} client={client}>{ui}</Providers>) };
}

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}
