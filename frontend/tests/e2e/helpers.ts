import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, type APIRequestContext, type BrowserContext, type Page } from "@playwright/test";

export const PASSWORD = "E2e-pass-12345";
export const FIXTURES = path.join(__dirname, "fixtures");

export function uniqueEmail(prefix = "e2e"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
}

interface MailboxMessage {
  to: string;
  kind: string;
  body: string;
}

/** Reads the latest verification/reset link from the backend's dev mailbox (/dev/mailbox). */
export async function latestToken(request: APIRequestContext, email: string, kind = "verify_email"): Promise<string> {
  let token: string | null = null;
  await expect
    .poll(
      async () => {
        const res = await request.get(`/dev/mailbox?to=${encodeURIComponent(email)}`);
        if (!res.ok()) return null;
        const messages = (await res.json()) as MailboxMessage[];
        const msg = messages.find((m) => m.kind === kind);
        token = msg ? (/token=([\w-]+)/.exec(msg.body)?.[1] ?? null) : null;
        return token;
      },
      { message: `waiting for ${kind} email to ${email}`, timeout: 15_000 },
    )
    .not.toBeNull();
  return token!;
}

/** Fast path for specs that only need a signed-in user: register + verify via the API. */
export async function createVerifiedUser(page: Page, opts: { displayName?: string; language?: "en" | "hi" } = {}) {
  const email = uniqueEmail();
  const reg = await page.request.post("/api/v1/auth/register", {
    data: {
      email,
      password: PASSWORD,
      display_name: opts.displayName ?? "E2E Tester",
      accept_terms: true,
      accept_privacy: true,
      acknowledge_research_prototype: true,
      language: opts.language ?? "en",
    },
  });
  expect(reg.status()).toBe(201);
  const token = await latestToken(page.request, email);
  // page.request shares the browser context's cookie jar, so this signs the browser in.
  const verify = await page.request.post("/api/v1/auth/verify-email", { data: { token } });
  expect(verify.ok()).toBeTruthy();
  return { email, password: PASSWORD };
}

async function csrf(context: BrowserContext): Promise<string> {
  const cookies = await context.cookies();
  return cookies.find((c) => c.name === "hl_csrf")?.value ?? "";
}

/** Uploads a synthetic report through the API and waits until its analysis job finishes. */
export async function uploadViaApi(page: Page, fixture: string): Promise<string> {
  const res = await page.request.post("/api/v1/reports", {
    headers: { "X-CSRF-Token": await csrf(page.context()) },
    multipart: {
      file: { name: fixture, mimeType: "application/pdf", buffer: readFileSync(path.join(FIXTURES, fixture)) },
      upload_source: "file",
      consent_medical_processing: "true",
      subject_is_account_holder: "true",
    },
  });
  expect([200, 201]).toContain(res.status());
  const body = (await res.json()) as { report: { id: string }; job: { id: string } | null };
  if (body.job) {
    await expect
      .poll(
        async () => {
          const j = await page.request.get(`/api/v1/jobs/${body.job!.id}`);
          return ((await j.json()) as { status: string }).status;
        },
        { timeout: 60_000, intervals: [1000] },
      )
      .toBe("completed");
  }
  return body.report.id;
}

export async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}
