#!/usr/bin/env bash
# Import the HealthLens credential and workflows into a running n8n container.
#   INTERNAL_WEBHOOK_SECRET=... ./scripts/n8n_import.sh [container-name]
set -euo pipefail
CONTAINER="${1:-healthlens-n8n-1}"
if [[ -z "${INTERNAL_WEBHOOK_SECRET:-}" ]]; then
  if [[ -f .env ]]; then set -a; source .env; set +a; fi
fi
: "${INTERNAL_WEBHOOK_SECRET:?INTERNAL_WEBHOOK_SECRET must be set (same value as the backend)}"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Header Auth credential used by every internal HTTP node and by the report-analysis webhook.
cat > "$TMP/credentials.json" <<JSON
[{"id": "hlInternalApiCred", "name": "HealthLens internal API", "type": "httpHeaderAuth",
  "data": {"name": "Authorization", "value": "Bearer ${INTERNAL_WEBHOOK_SECRET}"}}]
JSON
docker cp "$TMP/credentials.json" "$CONTAINER:/tmp/hl-credentials.json"
docker exec "$CONTAINER" n8n import:credentials --input=/tmp/hl-credentials.json
docker exec -u root "$CONTAINER" rm -f /tmp/hl-credentials.json
for wf in error_handler report_analysis knowledge_ingestion knowledge_update; do
  docker exec "$CONTAINER" n8n import:workflow --input="/workflows/${wf}.json"
done
echo "Imported. Activate workflow A (and C for weekly updates) in the n8n UI at http://localhost:5678, then set ORCHESTRATOR=n8n in the backend."
