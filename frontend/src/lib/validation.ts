import { z } from "zod";

type T = (key: "email" | "passwordLength" | "passwordMix" | "passwordRequired" | "nameLength") => string;

export const PASSWORD_MIN = 10;

export function emailSchema(t: T) {
  return z.string().trim().min(1, t("email")).max(254, t("email")).email(t("email"));
}

/** Mirrors the backend policy: ≥10 characters with both letters and digits. */
export function newPasswordSchema(t: T) {
  return z
    .string()
    .min(PASSWORD_MIN, t("passwordLength"))
    .max(128, t("passwordLength"))
    .refine((v) => /[A-Za-z]/.test(v) && /\d/.test(v), t("passwordMix"));
}

export function isStrongPassword(v: string): boolean {
  return v.length >= PASSWORD_MIN && v.length <= 128 && /[A-Za-z]/.test(v) && /\d/.test(v);
}
