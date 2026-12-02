# Seed knowledge base — provenance

The seed knowledge base is a set of **verbatim snapshots** of public-domain or openly licensed medical guidance, fetched through the configured connectors on the retrieval date shown and stored here so the retrieval index can be rebuilt offline (`make seed`). The text is indexed for retrieval; model weights are not fine-tuned on these documents or on user reports.

* **Review status:** every document is `source_verified` — it passed the automated provenance check (approved registry source, licence recorded, URL inside the approved prefix). **No document has been clinically reviewed.** The UI labels them "Source-verified (not clinician-reviewed)".
* **Licences:** MedlinePlus medical-test pages and health-topic summaries are NLM-authored and in the public domain (acknowledge MedlinePlus as the source; copyrighted A.D.A.M./ASHP content is never ingested). WHO fact sheets are CC BY-NC-SA 3.0 IGO (non-commercial research use with attribution). ICMR Standard Treatment Workflows are reproduced with prominent attribution under the ICMR website policy; that policy excludes third-party material and does not grant clinical approval.
* **Refresh:** `make ingest` re-fetches live content (robots.txt-aware, rate-limited) and rewrites the snapshots; changed documents become new versions and superseded versions are archived.
* **Indian sources:** ICMR Standard Treatment Workflows and per-document Indian government guidance are enabled for provenance-checked ingestion. ICMR-NIN dietary guidelines remain disabled pending reuse permission. Each snapshot is labelled `source_verified`; that records provenance and reuse metadata, not clinician review or validation of patient-specific advice. Commercial reuse requires a separate licence review.

## medlineplus_health_topics (20 documents)

| Title | URL | Last reviewed (source) | Retrieved |
|---|---|---|---|
| Prediabetes | https://medlineplus.gov/prediabetes.html |  | 2026-11-28 |
| Hypothyroidism | https://medlineplus.gov/hypothyroidism.html |  | 2026-11-28 |
| Nutrition | https://medlineplus.gov/nutrition.html |  | 2026-11-28 |
| Potassium | https://medlineplus.gov/potassium.html |  | 2026-11-28 |
| Diabetic Diet | https://medlineplus.gov/diabeticdiet.html |  | 2026-11-28 |
| Triglycerides | https://medlineplus.gov/triglycerides.html |  | 2026-11-28 |
| Exercise and Physical Fitness | https://medlineplus.gov/exerciseandphysicalfitness.html |  | 2026-11-28 |
| How to Lower Cholesterol | https://medlineplus.gov/howtolowercholesterol.html |  | 2026-11-28 |
| Hyperthyroidism | https://medlineplus.gov/hyperthyroidism.html |  | 2026-11-28 |
| Liver Diseases | https://medlineplus.gov/liverdiseases.html |  | 2026-11-28 |
| Jaundice | https://medlineplus.gov/jaundice.html |  | 2026-11-28 |
| Gout | https://medlineplus.gov/gout.html |  | 2026-11-28 |
| Chronic Kidney Disease | https://medlineplus.gov/chronickidneydisease.html |  | 2026-11-28 |
| Anemia | https://medlineplus.gov/anemia.html |  | 2026-11-28 |
| Cholesterol | https://medlineplus.gov/cholesterol.html |  | 2026-11-28 |
| Kidney Diseases | https://medlineplus.gov/kidneydiseases.html |  | 2026-11-28 |
| Diabetes | https://medlineplus.gov/diabetes.html |  | 2026-11-28 |
| Platelet Disorders | https://medlineplus.gov/plateletdisorders.html |  | 2026-11-28 |
| Blood Disorders | https://medlineplus.gov/blooddisorders.html |  | 2026-11-28 |
| Hepatitis | https://medlineplus.gov/hepatitis.html |  | 2026-11-28 |

## medlineplus_lab_tests (35 documents)

| Title | URL | Last reviewed (source) | Retrieved |
|---|---|---|---|
| Erythrocyte Sedimentation Rate (ESR) | https://medlineplus.gov/lab-tests/erythrocyte-sedimentation-rate-esr/ | 2024-12-02 | 2026-11-28 |
| Liver Function Tests | https://medlineplus.gov/lab-tests/liver-function-tests/ | 2023-12-05 | 2026-11-28 |
| Red Blood Cell (RBC) Count | https://medlineplus.gov/lab-tests/red-blood-cell-rbc-count/ | 2024-10-07 | 2026-11-28 |
| TSH (Thyroid-stimulating hormone) Test | https://medlineplus.gov/lab-tests/tsh-thyroid-stimulating-hormone-test/ | 2024-10-30 | 2026-11-28 |
| RDW (Red Cell Distribution Width) | https://medlineplus.gov/lab-tests/rdw-red-cell-distribution-width/ | 2024-10-15 | 2026-11-28 |
| AST Test | https://medlineplus.gov/lab-tests/ast-test/ | 2024-11-05 | 2026-11-28 |
| Bilirubin Blood Test | https://medlineplus.gov/lab-tests/bilirubin-blood-test/ | 2024-10-27 | 2026-11-28 |
| Platelet Tests | https://medlineplus.gov/lab-tests/platelet-tests/ | 2024-08-15 | 2026-11-28 |
| Triiodothyronine (T3) Tests | https://medlineplus.gov/lab-tests/triiodothyronine-t3-tests/ | 2024-01-10 | 2026-11-28 |
| Alkaline Phosphatase | https://medlineplus.gov/lab-tests/alkaline-phosphatase/ | 2024-11-05 | 2026-11-28 |
| Globulin Test | https://medlineplus.gov/lab-tests/globulin-test/ | 2024-11-04 | 2026-11-28 |
| Electrolyte Panel | https://medlineplus.gov/lab-tests/electrolyte-panel/ | 2024-03-12 | 2026-11-28 |
| Blood Glucose Test | https://medlineplus.gov/lab-tests/blood-glucose-test/ | 2024-12-30 | 2026-11-28 |
| BUN (Blood Urea Nitrogen) | https://medlineplus.gov/lab-tests/bun-blood-urea-nitrogen/ | 2024-10-27 | 2026-11-28 |
| ALT Blood Test | https://medlineplus.gov/lab-tests/alt-blood-test/ | 2024-11-05 | 2026-11-28 |
| Uric Acid Test | https://medlineplus.gov/lab-tests/uric-acid-test/ | 2026-07-15 | 2026-11-28 |
| White Blood Count (WBC) | https://medlineplus.gov/lab-tests/white-blood-count-wbc/ | 2024-08-06 | 2026-11-28 |
| Albumin Blood Test | https://medlineplus.gov/lab-tests/albumin-blood-test/ | 2024-12-09 | 2026-11-28 |
| Sodium Blood Test | https://medlineplus.gov/lab-tests/sodium-blood-test/ | 2024-12-02 | 2026-11-28 |
| Total Protein and Albumin/Globulin (A/G) Ratio | https://medlineplus.gov/lab-tests/total-protein-and-albumin-globulin-a-g-ratio/ | 2024-10-20 | 2026-11-28 |
| Hemoglobin A1C (HbA1c) Test | https://medlineplus.gov/lab-tests/hemoglobin-a1c-hba1c-test/ | 2025-05-20 | 2026-11-28 |
| Triglycerides Test | https://medlineplus.gov/lab-tests/triglycerides-test/ | 2024-12-09 | 2026-11-28 |
| Blood Differential | https://medlineplus.gov/lab-tests/blood-differential/ | 2024-10-09 | 2026-11-28 |
| Calcium Blood Test | https://medlineplus.gov/lab-tests/calcium-blood-test/ | 2024-12-02 | 2026-11-28 |
| Cholesterol Levels | https://medlineplus.gov/lab-tests/cholesterol-levels/ | 2024-10-15 | 2026-11-28 |
| Thyroxine (T4) Test | https://medlineplus.gov/lab-tests/thyroxine-t4-test/ | 2024-12-12 | 2026-11-28 |
| Red Blood Cell (RBC) Indices | https://medlineplus.gov/lab-tests/red-blood-cell-rbc-indices/ | 2024-10-07 | 2026-11-28 |
| Hemoglobin Test | https://medlineplus.gov/lab-tests/hemoglobin-test/ | 2024-10-27 | 2026-11-28 |
| Potassium Blood Test | https://medlineplus.gov/lab-tests/potassium-blood-test/ | 2024-11-12 | 2026-11-28 |
| Estimated Glomerular Filtration Rate (eGFR) and GFR Tests | https://medlineplus.gov/lab-tests/estimated-glomerular-filtration-rate-egfr-and-gfr-tests/ | 2026-09-30 | 2026-11-28 |
| MCV (Mean Corpuscular Volume) | https://medlineplus.gov/lab-tests/mcv-mean-corpuscular-volume/ | 2024-12-02 | 2026-11-28 |
| Hematocrit Test | https://medlineplus.gov/lab-tests/hematocrit-test/ | 2024-11-25 | 2026-11-28 |
| Creatinine Test | https://medlineplus.gov/lab-tests/creatinine-test/ | 2023-12-05 | 2026-11-28 |
| Chloride Blood Test | https://medlineplus.gov/lab-tests/chloride-blood-test/ | 2024-11-05 | 2026-11-28 |
| Gamma-glutamyl Transferase (GGT) Test | https://medlineplus.gov/lab-tests/gamma-glutamyl-transferase-ggt-test/ | 2024-07-29 | 2026-11-28 |

## who_fact_sheets (4 documents)

| Title | URL | Last reviewed (source) | Retrieved |
|---|---|---|---|
| Falls | https://www.who.int/news-room/fact-sheets/detail/falls |  | 2026-12-02 |
| Patient safety | https://www.who.int/news-room/fact-sheets/detail/patient-safety |  | 2026-12-02 |
| Anaemia | https://www.who.int/news-room/fact-sheets/detail/anaemia |  | 2026-12-02 |
| Diabetes | https://www.who.int/news-room/fact-sheets/detail/diabetes |  | 2026-12-02 |

## icmr_standard_treatment_workflows (7 documents)

| Title | URL | Retrieved |
|---|---|---|
| Standard Treatment Workflow: Type 2 Diabetes | https://www.icmr.gov.in/icmrobject/uploads/STWs/1726567245_diabetes_mellitus_type_2.pdf | 2026-12-02 |
| Standard Treatment Workflow: Severe Pneumonia | https://www.icmr.gov.in/icmrobject/uploads/STWs/1725952336_paediatrics_severe_pneumonia.pdf | 2026-12-02 |
| Standard Treatment Workflow: Asthma | https://www.icmr.gov.in/icmrobject/uploads/STWs/1725952329_pulmonology_asthma.pdf | 2026-12-02 |
| Standard Treatment Workflow: Chronic Kidney Disease | https://www.icmr.gov.in/icmrobject/uploads/STWs/1784807344_chronickidneydisease-updated.pdf | 2026-12-02 |
| Standard Treatment Workflow: Head Injury | https://www.icmr.gov.in/icmrobject/uploads/STWs/1726645069_2_head_injury.pdf | 2026-12-02 |
| Standard Treatment Workflow: Fracture Neck of Femur | https://www.icmr.gov.in/icmrobject/uploads/STWs/1726645315_4_fracture_neck_of_femur.pdf | 2026-12-02 |
| Standard Treatment Workflow: Stroke | https://www.icmr.gov.in/icmrobject/uploads/STWs/1725952342_neurology_stroke.pdf | 2026-12-02 |
