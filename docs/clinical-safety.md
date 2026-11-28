# Clinical safety design

> **The urgency rules are synthetic demonstration rules. They have not been reviewed or approved by
> a clinician and must not be used for real-patient triage.** The UI and every analysis state this.

## Urgency states

| State | Meaning | Triggered by | UI behaviour |
|---|---|---|---|
| 1 Lower apparent urgency | No warning signs found within the supported data | All verified results compared and within the laboratory's own reference intervals | Explanation + education; "does not guarantee absence of disease"; no location prompt |
| 2 Non-emergency medical review | Results need medical evaluation | Any verified value outside its lab reference interval; pregnancy-context rule | Consultation advice, education, follow-up |
| 3 Urgent medical review | Prompt evaluation may be needed | Urgent-value rules (e.g. glucose ≥ 400 mg/dL, platelets < 50 ×10³/µL, creatinine ≥ 5 mg/dL, eGFR < 15); critical values in a report older than 7 days | Prominent banner, facility discovery offered (location only after consent) |
| 4 Potential emergency | Possible emergency | Verified critical-value rules (e.g. K⁺ ≤ 2.8 or ≥ 6.2 mmol/L, Na⁺ ≤ 120 or ≥ 160, glucose < 54 or ≥ 500 mg/dL, Hb < 7 g/dL, platelets < 20 ×10³/µL) or any reported emergency symptom | Emergency instructions and 112 shown immediately (before RAG/AI), ED discovery |
| 5 Unable to assess | Not enough reliable information | Unverifiable/contradictory safety-relevant values, unsupported or unreadable reports, no reference intervals, paediatric reports, low verification coverage | Explains what is missing, asks for clarification/clearer copy, recommends professional review |

Escalation priority when several apply: 4 > 3 > 5 > 2 > 1 — the engine never resolves uncertainty
towards lower urgency.

## Guarantees enforced in code

* Laboratory reference intervals are used only for the in/out-of-range comparison, **never** as
  emergency thresholds (`test_reference_range_is_not_an_emergency_threshold`).
* Only verified or user-confirmed values trigger value rules. A reading that *could* meet a critical
  rule but is unverified produces state 5 plus a clarification request — never state 1.
* Values reported with `<`/`>` are evaluated as intervals ("<10" platelets definitely meets "< 20").
* Missing symptoms are not treated as absent: if the symptom check has not been completed, the result
  says so, and a brief accessible emergency symptom check is offered on every result page.
* Old reports: critical values in reports older than 7 days are shown as *urgent review* with an
  explanation, because the current state is unknown.
* Pregnancy, paediatric age and known conditions are considered (context rules; education filters).
* Extraction confidence is never presented as clinical confidence; retrieval scores are never shown as
  medical confidence; no AI severity percentages exist anywhere.
* RAG or LLM failures cannot suppress a verified warning (safety is persisted first; failures mark
  the analysis `failed_safe`, keeping the warning).
* The LLM cannot change urgency or next steps: those fields are produced by the safety engine; the
  verifier removes generated text that contradicts results or offers reassurance during urgent states.

## Rule governance

Rules live in `knowledge_base/clinical_rules/demo_rules_v1.yaml` with id, version, population,
message (en/hi) and source note. On start-up they are synchronised into `clinical_rules` /
`clinical_rule_versions` (new version on any change). Each analysis stores
`clinical_rule_evaluations` (rule id, version, inputs, triggered) for audit. `review_status =
clinician_approved` requires `approved_by` and `approved_at` (database CHECK constraint).

## Before any real-world use

1. Replace thresholds with locally approved, clinician-reviewed critical-value policies (per lab,
   age band, pregnancy).
2. Professional review of all safety-critical Hindi translations.
3. Clinical validation study with qualified reviewers (sensitivity for critical findings, false
   reassurance rate, abstention appropriateness) on real, consented, de-identified reports.
4. Regulatory classification and privacy impact assessment.
