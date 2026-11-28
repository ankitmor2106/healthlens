/**
 * Emergency warning symptom codes accepted by POST /reports/{id}/context.
 * Mirrors `symptom_rules.symptoms` in knowledge_base/clinical_rules/demo_rules_v1.yaml
 * (labels live in messages/*.json under `symptoms.items`). Synthetic demonstration rule set.
 */
export const EMERGENCY_SYMPTOMS = [
  "chest_pain",
  "breathing_difficulty",
  "fainting",
  "confusion",
  "stroke_signs",
  "severe_bleeding",
  "seizure",
  "severe_abdominal_pain",
  "high_fever_low_immunity",
] as const;

export type EmergencySymptom = (typeof EMERGENCY_SYMPTOMS)[number];
