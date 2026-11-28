# Hindi translation review

Status: **pending professional review** — all Hindi text was written for this prototype by the
development team/AI and has not been reviewed by a qualified medical translator.

Safety-critical strings that must be reviewed before any real-world use:

| Location | Content |
|---|---|
| `backend/app/clinical_engine/messages.py` | Urgency headlines, recommended actions, emergency instructions (112), verification/coverage messages, missing-information prompts |
| `knowledge_base/clinical_rules/demo_rules_v1.yaml` | Per-rule safety messages, emergency symptom labels, pregnancy/paediatric/old-report messages |
| `backend/app/education/engine.py` | Education section labels, dietary caution, emergency note |
| `backend/app/ai/extractive.py` | Explanation templates (value comparisons, questions for clinicians) |
| `frontend/messages/hi.json` | All UI strings, including the emergency banner, symptom check and consent text |

Rules applied:

* Test names, numbers, units and citations stay in their original form.
* LLM-generated Hindi (when `AI_PROVIDER=anthropic`) is produced only by translating already-verified
  English content and is **rejected automatically** if any number or identifier changes; the analysis
  then falls back to verified English. Such text is labelled
  `machine_translated_pending_professional_review` in the UI.
* Retrieved evidence passages are English (MedlinePlus/WHO) and are shown as English quotations.
