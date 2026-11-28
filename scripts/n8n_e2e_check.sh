#!/usr/bin/env bash
# Live check: import the n8n workflows into a throwaway n8n container, activate workflow A and the
# error handler, then upload a synthetic report to a backend running with ORCHESTRATOR=n8n and wait
# for n8n to drive the job to completion through the internal stage endpoints.
#
#   ./scripts/n8n_e2e_check.sh            (requires Docker, local Postgres, uv)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRET="${INTERNAL_WEBHOOK_SECRET:-n8n-e2e-$(openssl rand -hex 16)}"
PORT="${N8N_CHECK_API_PORT:-8001}"
IMAGE="docker.n8n.io/n8nio/n8n:2.45.3"
NAME="hl-n8n-check"
export DATABASE_URL="${DATABASE_URL:-postgresql://localhost:5432/healthlens}"

cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "› starting n8n"
docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d --name "$NAME" -p 127.0.0.1:5678:5678 \
  -e N8N_BLOCK_ENV_ACCESS_IN_NODE=false -e N8N_DIAGNOSTICS_ENABLED=false -e N8N_RUNNERS_ENABLED=true \
  -e HEALTHLENS_API_URL="http://host.docker.internal:${PORT}" -e N8N_INTERNAL_WEBHOOK_BASE=http://localhost:5678 \
  -e EXECUTIONS_DATA_SAVE_ON_SUCCESS=none -e N8N_SECURE_COOKIE=false \
  -v "$ROOT/automation/n8n:/workflows:ro" "$IMAGE" >/dev/null
for _ in $(seq 1 60); do curl -fsS http://127.0.0.1:5678/healthz >/dev/null 2>&1 && break; sleep 2; done

echo "› importing credential + workflows"
INTERNAL_WEBHOOK_SECRET="$SECRET" "$ROOT/scripts/n8n_import.sh" "$NAME"
for id in HealthLensWfD001 HealthLensWfA001; do
  docker exec "$NAME" n8n publish:workflow --id="$id" >/dev/null 2>&1 \
    || docker exec "$NAME" n8n update:workflow --id="$id" --active=true
done
docker restart "$NAME" >/dev/null
for _ in $(seq 1 60); do curl -fsS http://127.0.0.1:5678/healthz >/dev/null 2>&1 && break; sleep 2; done
sleep 5

echo "› starting backend with ORCHESTRATOR=n8n on :$PORT"
cd "$ROOT/backend"
ORCHESTRATOR=n8n N8N_WEBHOOK_URL=http://127.0.0.1:5678/webhook/healthlens-report-analysis INTERNAL_WEBHOOK_SECRET="$SECRET" \
  EMBEDDED_WORKER=false RATE_LIMIT_ENABLED=false uv run uvicorn app.main:app --host 0.0.0.0 --port "$PORT" > /tmp/hl-n8n-api.log 2>&1 &
API_PID=$!
for _ in $(seq 1 60); do curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 && break; sleep 1; done

echo "› uploading a synthetic report"
PYTHONPATH=. uv run python - "$PORT" <<'PY'
import re, sys, time, uuid, httpx
from pathlib import Path
port = sys.argv[1]
base = f"http://127.0.0.1:{port}"
c = httpx.Client(base_url=base, timeout=60)
email = f"n8n-{uuid.uuid4().hex[:6]}@example.com"
c.post("/api/v1/auth/register", json={"email": email, "password": "N8n-check-pass1", "accept_terms": True, "accept_privacy": True,
                                      "acknowledge_research_prototype": True}).raise_for_status()
token = re.search(r"token=([\w-]+)", c.get("/dev/mailbox", params={"to": email}).json()[0]["body"]).group(1)
c.post("/api/v1/auth/verify-email", json={"token": token}).raise_for_status()
h = {"X-CSRF-Token": c.cookies.get("hl_csrf")}
pdf = Path("../evaluation/synthetic_reports/mild_05.pdf")
if not pdf.exists():
    sys.exit("generate synthetic reports first: uv run python ../evaluation/run_benchmarks.py generate")
r = c.post("/api/v1/reports", files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")}, data={"consent_medical_processing": "true"}, headers=h)
r.raise_for_status()
job = r.json()["job"]
print("job", job["id"], "orchestrator", job["orchestrator"])
for _ in range(180):
    j = c.get(f"/api/v1/jobs/{job['id']}").json()
    if j["status"] not in ("queued", "processing"):
        break
    time.sleep(2)
print("final status:", j["status"], [(s["key"], s["status"]) for s in j["stages"]], j.get("error_code"))
sys.exit(0 if j["status"] == "completed" else 1)
PY
echo "› n8n end-to-end check passed"
