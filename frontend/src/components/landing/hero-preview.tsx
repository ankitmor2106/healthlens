"use client";

import { motion } from "framer-motion";
import { useTranslations } from "next-intl";
import { BookOpenCheck, Gauge, ListChecks, Scale } from "lucide-react";
import { UrgencyBadge } from "@/components/safety/urgency-badge";
import type { Urgency } from "@/lib/api/types";

const ITEMS = [
  { key: "urgency", icon: Gauge },
  { key: "results", icon: Scale },
  { key: "sources", icon: BookOpenCheck },
  { key: "next", icon: ListChecks },
] as const;

const STATES: Urgency[] = ["lower_apparent_urgency", "non_emergency_review", "urgent_review", "potential_emergency", "unable_to_assess"];

/** Illustrative summary of what an analysis contains (no sample patient data, no claims). */
export function HeroPreview() {
  const t = useTranslations("landing");
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: "easeOut" }}
      className="rounded-3xl border border-border bg-card p-6 shadow-card sm:p-8"
    >
      <h2 className="text-lg font-semibold">{t("previewTitle")}</h2>
      <ul className="mt-5 space-y-4">
        {ITEMS.map(({ key, icon: Icon }) => (
          <li key={key} className="flex items-start gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary">
              <Icon className="size-[18px]" aria-hidden />
            </span>
            <span className="pt-1.5 text-[15px] leading-snug">{t(`previewItems.${key}`)}</span>
          </li>
        ))}
      </ul>
      <div className="mt-6 flex flex-wrap gap-2 border-t border-border pt-5">
        {STATES.map((u) => (
          <UrgencyBadge key={u} urgency={u} />
        ))}
      </div>
    </motion.div>
  );
}
