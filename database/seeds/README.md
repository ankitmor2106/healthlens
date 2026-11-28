# Seeds

The database contains no seeded users or patient data. Seeding is done through application commands so
that provenance and versioning are recorded:

| What | Command |
|---|---|
| Medical knowledge base (offline, from committed snapshots in `knowledge_base/seed_data/snapshots`) | `cd backend && uv run python -m app.medical_rag.cli seed` |
| Clinical rules (synthetic demonstration set) into `clinical_rules` / `clinical_rule_versions` | runs automatically on API start, or `uv run python -m app.manage sync-rules` |
| Promote a registered user to administrator / clinical reviewer | `uv run python -m app.manage set-role --email you@example.com --role admin` |
| Synthetic demo reports (files to upload, not DB rows) | `uv run python ../evaluation/run_benchmarks.py generate` → `evaluation/synthetic_reports/` |
