"""Generate the importable n8n workflow JSON files in automation/n8n/.

    python3 scripts/build_n8n_workflows.py

Workflows only pass opaque job / source identifiers; all medical content stays inside the
HealthLens backend. Every internal call authenticates with the "HealthLens internal API"
Header Auth credential (Authorization: Bearer <INTERNAL_WEBHOOK_SECRET>) and every workflow
references the error-handler workflow. Executions are configured not to retain successful
run data.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "automation" / "n8n"
VERSION = "2026.11-1"
CRED = {"httpHeaderAuth": {"id": "hlInternalApiCred", "name": "HealthLens internal API"}}
API = "={{ $env.HEALTHLENS_API_URL || 'http://backend:8000' }}"
IDS = {"A": "HealthLensWfA001", "B": "HealthLensWfB001", "C": "HealthLensWfC001", "D": "HealthLensWfD001"}
SETTINGS = {
    "executionOrder": "v1",
    "saveDataSuccessExecution": "none",
    "saveDataErrorExecution": "all",
    "saveManualExecutions": False,
    "saveExecutionProgress": False,
    "executionTimeout": 3600,
    "errorWorkflow": IDS["D"],
    "callerPolicy": "workflowsFromSameOwner",
}


_counter = [0]


def nid() -> str:
    """Deterministic ids so regenerated files are stable."""
    _counter[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"healthlens-n8n-{_counter[0]}"))


def node(name: str, ntype: str, version: float, x: int, y: int, params: dict, **extra) -> dict:  # type: ignore[type-arg]
    n = {"id": nid(), "name": name, "type": ntype, "typeVersion": version, "position": [x, y], "parameters": params}
    n.update(extra)
    return n


def http(name: str, x: int, y: int, method: str, path: str, body: dict | None = None, timeout_ms: int = 600_000) -> dict:  # type: ignore[type-arg]
    params: dict = {  # type: ignore[type-arg]
        "method": method,
        "url": API + path,
        "authentication": "genericCredentialType",
        "genericAuthType": "httpHeaderAuth",
        "options": {"timeout": timeout_ms, "response": {"response": {"neverError": True, "fullResponse": False}}},
    }
    if body is not None:
        params.update({"sendBody": True, "specifyBody": "json", "jsonBody": "=" + json.dumps(body)})
    return node(name, "n8n-nodes-base.httpRequest", 4.2, x, y, params, credentials=CRED,
                retryOnFail=True, maxTries=3, waitBetweenTries=5000)


def if_node(name: str, x: int, y: int, expr: str) -> dict:  # type: ignore[type-arg]
    return node(name, "n8n-nodes-base.if", 2, x, y, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
            "conditions": [{"id": nid(), "leftValue": expr, "rightValue": True,
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and",
        },
        "options": {},
    })


def wait(name: str, x: int, y: int, seconds_expr: str | int) -> dict:  # type: ignore[type-arg]
    return node(name, "n8n-nodes-base.wait", 1.1, x, y, {"amount": seconds_expr, "unit": "seconds"}, webhookId=nid())


def connect(conns: dict, src: str, dst: str, output: int = 0) -> None:  # type: ignore[type-arg]
    main = conns.setdefault(src, {"main": []})["main"]
    while len(main) <= output:
        main.append([])
    main[output].append({"node": dst, "type": "main", "index": 0})


def workflow(key: str, name: str, nodes: list, conns: dict, description: str) -> dict:  # type: ignore[type-arg]
    return {
        "id": IDS[key], "name": name, "nodes": nodes, "connections": conns, "active": False,
        "settings": {**SETTINGS, **({"errorWorkflow": None} if key == "D" else {})},
        "pinData": {}, "tags": [], "versionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{key}-{VERSION}")),
        "meta": {"templateCredsSetupCompleted": False, "healthlensVersion": VERSION, "description": description},
    }


# ---------------------------------------------------------------------------------------
def build_a() -> dict:  # type: ignore[type-arg]
    nodes, conns = [], {}
    nodes.append(node("Authenticated webhook", "n8n-nodes-base.webhook", 2, 0, 300, {
        "httpMethod": "POST", "path": "healthlens-report-analysis", "authentication": "headerAuth",
        "responseMode": "onReceived", "responseCode": 202, "options": {"rawBody": False}}, credentials=CRED, webhookId=nid()))
    nodes.append(node("Extract job id", "n8n-nodes-base.code", 2, 220, 300, {"jsCode": (
        "const body = $input.first().json.body || {};\n"
        "const id = String(body.job_id || '');\n"
        "if (!/^[0-9a-f-]{36}$/i.test(id)) { throw new Error('invalid job_id'); }\n"
        "return [{ json: { job_id: id, attempt: 0 } }];")}))
    connect(conns, "Authenticated webhook", "Extract job id")
    nodes.append(http("Validate job", 440, 300, "GET", "/internal/v1/jobs/{{ $json.job_id }}", timeout_ms=30_000))
    connect(conns, "Extract job id", "Validate job")
    nodes.append(if_node("Job is runnable?", 660, 300, "={{ ['queued','processing'].includes($json.status) }}"))
    connect(conns, "Validate job", "Job is runnable?")
    stages = [
        ("validate", "Validate report"), ("extract", "Extract document"), ("verify_extraction", "Verify results"),
        ("normalize", "Normalize terminology"), ("safety", "Clinical safety check"), ("retrieve", "Retrieve medical evidence"),
        ("interpret", "Generate AI analysis"), ("verify_claims", "Verify claims"), ("finalize", "Save analysis"),
    ]
    prev, prev_out = "Job is runnable?", 0
    x = 900
    for stage, label in stages:
        nodes.append(http(label, x, 300, "POST", f"/internal/v1/jobs/{{{{ $('Extract job id').first().json.job_id }}}}/stages/{stage}"))
        connect(conns, prev, label, prev_out)
        gate = f"{label}: continue?"
        nodes.append(if_node(gate, x + 220, 300, "={{ $json.continue === true }}"))
        connect(conns, label, gate)
        retry_if = f"{label}: retryable?"
        nodes.append(if_node(retry_if, x + 220, 520, "={{ $json.retryable === true && ($runIndex || 0) < 4 }}"))
        connect(conns, gate, retry_if, 1)
        backoff = f"{label}: backoff"
        nodes.append(wait(backoff, x + 440, 620, "={{ Math.min(300, 10 * Math.pow(2, $runIndex || 0)) }}"))
        connect(conns, retry_if, backoff, 0)
        connect(conns, backoff, label)
        connect(conns, retry_if, "Update job status", 1)
        prev, prev_out = gate, 0
        x += 480
    nodes.append(http("Update job status", x, 300, "GET", "/internal/v1/jobs/{{ $('Extract job id').first().json.job_id }}", timeout_ms=30_000))
    connect(conns, prev, "Update job status", 0)
    nodes.append(node("Not runnable (no-op)", "n8n-nodes-base.noOp", 1, 900, 80, {}))
    connect(conns, "Job is runnable?", "Not runnable (no-op)", 1)
    return workflow("A", "HealthLens – A. Medical report analysis", nodes, conns,
                    "Authenticated webhook → validate → extract → verify → normalize → safety → retrieve → interpret → verify claims → save → status. "
                    "Pauses cleanly when the backend reports requires_clarification. Bounded retries with exponential backoff for transient failures.")


def build_b() -> dict:  # type: ignore[type-arg]
    nodes, conns = [], {}
    nodes.append(node("Manual start", "n8n-nodes-base.manualTrigger", 1, 0, 200, {}))
    nodes.append(node("Authenticated webhook", "n8n-nodes-base.webhook", 2, 0, 420, {
        "httpMethod": "POST", "path": "healthlens-knowledge-ingest", "authentication": "headerAuth", "responseMode": "onReceived",
        "responseCode": 202, "options": {}}, credentials=CRED, webhookId=nid()))
    nodes.append(http("Approved source registry", 240, 300, "GET", "/internal/v1/knowledge/sources", timeout_ms=30_000))
    connect(conns, "Manual start", "Approved source registry")
    connect(conns, "Authenticated webhook", "Approved source registry")
    nodes.append(node("Enabled sources only", "n8n-nodes-base.code", 2, 480, 300, {"jsCode": (
        "const srcs = ($input.first().json.sources || []).filter(s => s.enabled);\n"
        "if (!srcs.length) { throw new Error('no enabled sources in registry'); }\n"
        "return [{ json: { sources: srcs.map(s => s.id) } }];")}))
    connect(conns, "Approved source registry", "Enabled sources only")
    nodes.append(http("Retrieve, parse, clean, chunk, embed → staging", 720, 300, "POST", "/internal/v1/knowledge/ingest",
                      {"mode": "ingest", "from_snapshot": False}, timeout_ms=60_000))
    connect(conns, "Enabled sources only", "Retrieve, parse, clean, chunk, embed → staging")
    nodes.append(wait("Wait for ingestion", 960, 300, 60))
    connect(conns, "Retrieve, parse, clean, chunk, embed → staging", "Wait for ingestion")
    nodes.append(http("Ingestion status", 1200, 300, "GET", "/internal/v1/knowledge/jobs?limit=10", timeout_ms=30_000))
    connect(conns, "Wait for ingestion", "Ingestion status")
    nodes.append(if_node("Still running?", 1440, 300, "={{ $json.running === true && ($runIndex || 0) < 30 }}"))
    connect(conns, "Ingestion status", "Still running?")
    connect(conns, "Still running?", "Wait for ingestion", 0)
    nodes.append(http("Review queue (automated provenance passed)", 1680, 420, "GET", "/internal/v1/knowledge/review-queue", timeout_ms=30_000))
    connect(conns, "Still running?", "Review queue (automated provenance passed)", 1)
    nodes.append(node("Create review tasks", "n8n-nodes-base.code", 2, 1920, 420, {"jsCode": (
        "const q = $input.first().json;\n"
        "// Approved content is published by the backend only after automated provenance checks;\n"
        "// clinical review tasks are summarised here for the clinical reviewer queue.\n"
        "return [{ json: { review_tasks: q.awaiting_clinical_review || [], total: q.total || 0,\n"
        "  note: 'Documents remain labelled source_verified (not clinician-reviewed) until a clinical reviewer approves them in the admin UI.' } }];")}))
    connect(conns, "Review queue (automated provenance passed)", "Create review tasks")
    return workflow("B", "HealthLens – B. Medical knowledge ingestion", nodes, conns,
                    "Approved source registry → authorised retrieval → parse/clean/chunk/metadata/embed (backend) → staging → automated provenance review → publish → review tasks.")


def build_c() -> dict:  # type: ignore[type-arg]
    nodes, conns = [], {}
    nodes.append(node("Weekly schedule", "n8n-nodes-base.scheduleTrigger", 1.2, 0, 300, {
        "rule": {"interval": [{"field": "weeks", "weeksInterval": 1, "triggerAtDay": [1], "triggerAtHour": 3}]}}))
    nodes.append(http("Check approved sources for changes", 240, 300, "POST", "/internal/v1/knowledge/ingest",
                      {"mode": "update_check", "from_snapshot": False}, timeout_ms=60_000))
    connect(conns, "Weekly schedule", "Check approved sources for changes")
    nodes.append(wait("Wait for update check", 480, 300, 120))
    connect(conns, "Check approved sources for changes", "Wait for update check")
    nodes.append(http("Update status", 720, 300, "GET", "/internal/v1/knowledge/jobs?limit=10", timeout_ms=30_000))
    connect(conns, "Wait for update check", "Update status")
    nodes.append(if_node("Still running?", 960, 300, "={{ $json.running === true && ($runIndex || 0) < 30 }}"))
    connect(conns, "Update status", "Still running?")
    connect(conns, "Still running?", "Wait for update check", 0)
    nodes.append(if_node("Documents changed?", 1200, 420, "={{ ($json.documents_changed || 0) > 0 }}"))
    connect(conns, "Still running?", "Documents changed?", 1)
    nodes.append(http("Review queue for updated versions", 1440, 360, "GET", "/internal/v1/knowledge/review-queue", timeout_ms=30_000))
    connect(conns, "Documents changed?", "Review queue for updated versions", 0)
    nodes.append(node("Create review tasks", "n8n-nodes-base.code", 2, 1680, 360, {"jsCode": (
        "const q = $input.first().json;\n"
        "return [{ json: { review_tasks: q.awaiting_clinical_review || [], total: q.total || 0,\n"
        "  note: 'New versions were published after automated provenance checks; superseded versions were archived by the backend.' } }];")}))
    connect(conns, "Review queue for updated versions", "Create review tasks")
    nodes.append(node("No changes", "n8n-nodes-base.noOp", 1, 1440, 520, {}))
    connect(conns, "Documents changed?", "No changes", 1)
    return workflow("C", "HealthLens – C. Medical knowledge updates", nodes, conns,
                    "Weekly: re-fetch approved sources, version changed documents, archive superseded/removed ones, create review tasks.")


def build_d() -> dict:  # type: ignore[type-arg]
    nodes, conns = [], {}
    nodes.append(node("Error trigger", "n8n-nodes-base.errorTrigger", 1, 0, 300, {}))
    nodes.append(node("Classify failure (sanitized)", "n8n-nodes-base.code", 2, 240, 300, {"jsCode": (
        "const e = $input.first().json;\n"
        "const msg = String((e.execution && e.execution.error && e.execution.error.message) || '').slice(0, 300);\n"
        "// Only opaque identifiers are extracted; no request/response bodies are forwarded.\n"
        "const m = msg.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i);\n"
        "const attempt = Number((e.execution && e.execution.retryOf) ? 1 : 0);\n"
        "return [{ json: { workflow: String((e.workflow && e.workflow.name) || 'unknown').slice(0, 100),\n"
        "  node: String((e.execution && e.execution.lastNodeExecuted) || '').slice(0, 100),\n"
        "  execution_id: String((e.execution && e.execution.id) || ''), job_id: m ? m[0] : null,\n"
        "  error_message: msg, attempt } }];")}))
    connect(conns, "Error trigger", "Classify failure (sanitized)")
    nodes.append(http("Record sanitized diagnostics", 480, 300, "POST", "/internal/v1/errors",
                      {"workflow": "{{ $json.workflow }}", "node": "{{ $json.node }}", "execution_id": "{{ $json.execution_id }}",
                       "job_id": "{{ $json.job_id }}", "error_message": "{{ $json.error_message }}", "attempt": "{{ $json.attempt }}"},
                      timeout_ms=30_000))
    connect(conns, "Classify failure (sanitized)", "Record sanitized diagnostics")
    nodes.append(if_node("Transient and job known?", 720, 300,
                         "={{ $json.retry === true && !!$('Classify failure (sanitized)').first().json.job_id }}"))
    connect(conns, "Record sanitized diagnostics", "Transient and job known?")
    nodes.append(wait("Exponential backoff", 960, 220, "={{ $('Record sanitized diagnostics').first().json.backoff_seconds || 30 }}"))
    connect(conns, "Transient and job known?", "Exponential backoff", 0)
    nodes.append(node("Re-dispatch job (idempotent)", "n8n-nodes-base.httpRequest", 4.2, 1200, 220, {
        "method": "POST", "url": "={{ $env.N8N_INTERNAL_WEBHOOK_BASE || 'http://localhost:5678' }}/webhook/healthlens-report-analysis",
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth", "sendBody": True, "specifyBody": "json",
        "jsonBody": "={\"job_id\": \"{{ $('Classify failure (sanitized)').first().json.job_id }}\"}",
        "options": {"timeout": 30000}}, credentials=CRED))
    connect(conns, "Exponential backoff", "Re-dispatch job (idempotent)")
    nodes.append(node("Permanent failure recorded", "n8n-nodes-base.noOp", 1, 960, 420, {}))
    connect(conns, "Transient and job known?", "Permanent failure recorded", 1)
    return workflow("D", "HealthLens – D. Error handling", nodes, conns,
                    "Error trigger → classify → record sanitized diagnostics → retry transient failures within limits (re-dispatch is idempotent) → otherwise the backend marks the job failed.")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, builder in (("report_analysis.json", build_a), ("knowledge_ingestion.json", build_b),
                           ("knowledge_update.json", build_c), ("error_handler.json", build_d)):
        wf = builder()
        names = [n["name"] for n in wf["nodes"]]
        assert len(names) == len(set(names)), f"duplicate node names in {fname}"
        for src, c in wf["connections"].items():
            assert src in names, src
            for outs in c["main"]:
                for link in outs:
                    assert link["node"] in names, link["node"]
        (OUT / fname).write_text(json.dumps(wf, indent=2) + "\n")
        print(f"wrote {fname}: {len(wf['nodes'])} nodes")


if __name__ == "__main__":
    main()
