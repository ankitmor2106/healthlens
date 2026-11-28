# Clinical rules

* `analyte_catalog.yaml` — terminology (aliases → canonical analytes, curated LOINC codes pending terminology review),
  validated unit conversions and physiologic plausibility ranges (used only to detect extraction errors).
* `demo_rules_v1.yaml` — **synthetic demonstration** urgency rules (critical/urgent value thresholds, emergency
  warning symptoms, pregnancy/paediatric context, old-report handling). They are **not clinically validated** and
  no clinician has approved them. They are synchronised into `clinical_rules` / `clinical_rule_versions` on API start
  (every evaluation records the rule id and version). Replace them with locally approved rules before any real use;
  approval requires `approved_by` + `approved_at` (enforced by a database CHECK constraint).
