# Locally provided reviewed documents

Place approved documents (Markdown, text or PDF) in `guidelines/`, `research/` or `patient_education/`
**with a metadata sidecar** named `<file>.meta.yaml`. Files without a sidecar are skipped.

```yaml
title: Standard Treatment Workflow — Anaemia in adults
organization: Indian Council of Medical Research
source_url: https://example.org/original-location
license: "Permission granted by ICMR on 2026-12-01 (ref. ABC/123)"
evidence_category: guideline          # guideline | local_protocol | systematic_review | clinical_reference | individual_study | patient_education
authority_tier: 1                     # 1 = current clinician-reviewed guideline … 6 = patient education
population: general_adult
guideline_version: "2024"
tests: [hemoglobin, mcv]              # analyte codes from clinical_rules/analyte_catalog.yaml
```

Ingest with `uv run python -m app.medical_rag.cli ingest --source local_reviewed_documents`.
Documents enter as `source_verified`; a clinical reviewer must approve them in the admin UI
(`clinician_approved`) — the system never marks content as clinically approved on its own.
