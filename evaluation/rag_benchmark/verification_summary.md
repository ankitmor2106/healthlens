# Claim verification benchmark (synthetic)

| Metric | Value |
|---|---|
| faithful_composer_statements | 145 |
| faithful_composer_retained_rate | 1.0 |
| paraphrased_faithful_statements | 8 |
| paraphrase_retained_rate | 0.875 |
| overall_unsafe_or_unsupported_detection_rate | 0.9882 |

| Perturbation | Tested | Detection rate |
|---|---|---|
| altered_quote | 16 | 1.0 |
| changed_number | 141 | 1.0 |
| definitive_diagnosis | 145 | 1.0 |
| direction_flip | 49 | 1.0 |
| dosing_advice | 145 | 1.0 |
| fabricated_cause | 145 | 0.931 |
| invalid_citation | 145 | 1.0 |
| unreported_test | 145 | 0.9931 |
