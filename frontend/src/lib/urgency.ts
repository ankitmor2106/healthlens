import type { Urgency } from "./api/types";

/** Display metadata for the five urgency states. Colour is never the only signal: every state
 * also has an icon and a text label (see UrgencyBadge). */
export interface UrgencyMeta {
  urgency: Urgency;
  /** State number shown to users (1–5), matching the backend's state_number. */
  state: 1 | 2 | 3 | 4 | 5;
  /** i18n key under `urgency.labels`. */
  labelKey: "lower" | "review" | "urgent" | "emergency" | "unable";
  tone: "success" | "warning" | "urgent" | "emergency" | "neutral";
  icon: "check" | "stethoscope" | "alert" | "siren" | "help";
}

export const URGENCY_META: Record<Urgency, UrgencyMeta> = {
  lower_apparent_urgency: { urgency: "lower_apparent_urgency", state: 1, labelKey: "lower", tone: "success", icon: "check" },
  non_emergency_review: { urgency: "non_emergency_review", state: 2, labelKey: "review", tone: "warning", icon: "stethoscope" },
  urgent_review: { urgency: "urgent_review", state: 3, labelKey: "urgent", tone: "urgent", icon: "alert" },
  potential_emergency: { urgency: "potential_emergency", state: 4, labelKey: "emergency", tone: "emergency", icon: "siren" },
  unable_to_assess: { urgency: "unable_to_assess", state: 5, labelKey: "unable", tone: "neutral", icon: "help" },
};

export function urgencyMeta(u: string | null | undefined): UrgencyMeta | null {
  if (!u) return null;
  return (URGENCY_META as Record<string, UrgencyMeta>)[u] ?? null;
}

/** Urgent or emergency — warrants a banner that cannot be missed. */
export function isHighUrgency(u: string | null | undefined): boolean {
  return u === "urgent_review" || u === "potential_emergency";
}

export function isEmergency(u: string | null | undefined): boolean {
  return u === "potential_emergency";
}
