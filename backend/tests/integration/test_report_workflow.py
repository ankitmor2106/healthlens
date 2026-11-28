"""End-to-end API workflow tests (upload → pipeline → analysis → download → deletion)."""

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from synthetic import SyntheticCase, build_case

from app.core.db import service_session
from app.models.tables import ReportAnalysisJob
from app.services.pipeline import run_stage, run_to_completion
from tests.conftest import register_and_login


def _upload(c, synth_dir: Path, case: SyntheticCase) -> dict:
    exp = build_case(case, synth_dir)
    data = (synth_dir / exp["file"]).read_bytes()
    r = c.post("/api/v1/reports", files={"file": (exp["file"], data, "application/pdf")}, data={"consent_medical_processing": "true"})
    assert r.status_code in (200, 201), r.text
    return r.json()


def test_full_analysis_workflow(user_client, synth_dir):
    c = user_client
    c.patch("/api/v1/profile", json={"date_of_birth": "1980-01-01", "sex": "male"})
    up = _upload(c, synth_dir, SyntheticCase(case_id=f"wf_{uuid.uuid4().hex[:6]}", title="t", panels=["cbc", "lipid", "lft"],
                                             overrides={"hemoglobin": "10.9", "mcv": "74.2", "alt": "88", "ldl_cholesterol": "162"},
                                             flags={"hemoglobin": "L", "mcv": "L", "alt": "H", "ldl_cholesterol": "H"}))
    report_id, job_id = up["report"]["id"], up["job"]["id"]
    assert up["job"]["status"] == "queued"
    result = run_to_completion(uuid.UUID(job_id))
    assert result.status == "completed"
    job = c.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "completed" and all(s["status"] == "done" for s in job["stages"])
    a = c.get(f"/api/v1/reports/{report_id}/analysis").json()
    assert a["status"] == "completed" and a["urgency_level"] == "non_emergency_review"
    assert a["generation_mode"] == "extractive" and a["is_demo"] is True
    view = a["view"]
    assert len(view["results"]) >= 20
    assert {f["type"] for f in view["important_findings"]} >= {"abnormal_value"}
    assert view["citations"], "explanations should cite retrieved sources"
    cited = {c_["key"] for c_ in view["citations"]}
    for f in view["important_findings"]:
        assert set(f["evidence_keys"]) <= cited
    assert view["verification"]["contradictions"] == 0
    assert a["safety"]["rules_review_status"] == "synthetic_demonstration"
    # Download, original file and history/trends
    pdf = c.get(f"/api/v1/reports/{report_id}/analysis/download?format=pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    js = c.get(f"/api/v1/reports/{report_id}/analysis/download?format=json")
    assert js.status_code == 200 and "analysis" in js.json()
    link = c.get(f"/api/v1/reports/{report_id}/file").json()["url"]
    assert c.get(link).content[:5] == b"%PDF-"
    assert c.get("/api/v1/reports", params={"report_type": "mixed"}).json()["total"] >= 1
    trends = c.get("/api/v1/trends").json()
    assert any(s["analyte_code"] == "hemoglobin" for s in trends["series"])
    # Emergency symptom check escalates immediately without AI
    r = c.post(f"/api/v1/reports/{report_id}/context", json={"symptoms": ["chest_pain"], "symptom_check_completed": True})
    assert r.json()["safety"]["urgency"] == "potential_emergency"
    assert r.json()["job_id"]
    # Deletion removes everything
    assert c.delete(f"/api/v1/reports/{report_id}").status_code == 204
    assert c.get(f"/api/v1/reports/{report_id}").status_code == 404
    with service_session() as s:
        assert s.execute(select(ReportAnalysisJob).where(ReportAnalysisJob.report_id == uuid.UUID(report_id))).first() is None


def test_emergency_warning_available_before_rag(user_client, synth_dir):
    c = user_client
    up = _upload(c, synth_dir, SyntheticCase(case_id=f"em_{uuid.uuid4().hex[:6]}", title="t", panels=["kft"],
                                             overrides={"potassium": "7.1"}, flags={"potassium": "H"}))
    job_id = uuid.UUID(up["job"]["id"])
    while True:
        r = run_stage(job_id)
        if r.stage == "safety":
            break
    job = c.get(f"/api/v1/jobs/{job_id}").json()
    assert job["preliminary_urgency"] == "potential_emergency"
    a = c.get(f"/api/v1/reports/{up['report']['id']}/analysis").json()
    assert a["status"] == "preliminary" and a["safety"]["emergency_instructions"]


def test_duplicate_upload_and_duplicate_job_prevention(user_client, synth_dir):
    c = user_client
    case = SyntheticCase(case_id=f"dup_{uuid.uuid4().hex[:6]}", title="t", panels=["thyroid"])
    first = _upload(c, synth_dir, case)
    exp_file = next(p for p in synth_dir.glob(f"{case.case_id}*"))
    second = c.post("/api/v1/reports", files={"file": (exp_file.name, exp_file.read_bytes(), "application/pdf")},
                    data={"consent_medical_processing": "true"})
    assert second.status_code == 200 and second.json()["duplicate"] is True
    again = c.post(f"/api/v1/reports/{first['report']['id']}/analyze").json()
    assert again["id"] == first["job"]["id"]  # active job reused, not duplicated


def test_upload_requires_consent_and_valid_file(user_client):
    c = user_client
    r = c.post("/api/v1/reports", files={"file": ("x.pdf", b"%PDF-1.4 broken", "application/pdf")}, data={"consent_medical_processing": "false"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"
    r = c.post("/api/v1/reports", files={"file": ("x.exe", b"MZ\x90\x00binary", "application/pdf")}, data={"consent_medical_processing": "true"})
    assert r.status_code == 415


def test_cross_account_isolation(app, user_client, synth_dir):
    from fastapi.testclient import TestClient

    up = _upload(user_client, synth_dir, SyntheticCase(case_id=f"iso_{uuid.uuid4().hex[:6]}", title="t", panels=["glucose"]))
    rid, jid = up["report"]["id"], up["job"]["id"]
    link = user_client.get(f"/api/v1/reports/{rid}/file").json()["url"]
    with TestClient(app) as other:
        info = register_and_login(other)
        other.headers.update({"X-CSRF-Token": info["csrf"]})
        assert other.get(f"/api/v1/reports/{rid}").status_code == 404
        assert other.get(f"/api/v1/reports/{rid}/analysis").status_code == 404
        assert other.get(f"/api/v1/jobs/{jid}").status_code == 404
        assert other.delete(f"/api/v1/reports/{rid}").status_code == 404
        assert other.post(f"/api/v1/reports/{rid}/context", json={"symptoms": []}).status_code == 404
        assert other.get(link).status_code == 401  # signed file link bound to its owner
        assert other.get("/api/v1/reports").json()["total"] == 0


def test_clarification_flow(user_client, synth_dir):
    """A safety-relevant value that cannot be verified pauses the job for confirmation."""
    c = user_client
    up = _upload(c, synth_dir, SyntheticCase(case_id=f"cl_{uuid.uuid4().hex[:6]}", title="t", panels=["kft"]))
    job_id = uuid.UUID(up["job"]["id"])
    # Run extraction, then corrupt the potassium reading to simulate an OCR disagreement.
    for _ in range(3):
        run_stage(job_id)
    with service_session() as s:
        import copy

        job = s.get(ReportAnalysisJob, job_id)
        raws = copy.deepcopy(job.stage_outputs["raw_results"])
        for r in raws:
            if r["original_name"].startswith("Potassium"):
                r["raw_value_text"] = "6.B"
                r["verification_status"] = "conflict"
        job.stage_outputs = {**job.stage_outputs, "raw_results": raws}
    res = run_to_completion(job_id)
    assert res.status == "paused"
    job = c.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "requires_clarification" and job["clarification_items"]
    item = job["clarification_items"][0]
    r = c.post(f"/api/v1/jobs/{job_id}/clarify", json={"items": [{"result_id": item["result_id"], "action": "correct", "value": "4.3"}]})
    assert r.status_code == 202
    assert run_to_completion(job_id).status == "completed"
    a = c.get(f"/api/v1/reports/{up['report']['id']}/analysis").json()
    k = next(x for x in a["view"]["results"] if x["analyte_code"] == "potassium")
    assert k["verification_status"] == "user_confirmed" and k["value"] == "4.3"


def test_account_deletion_removes_files_and_data(app, synth_dir):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings

    with TestClient(app) as c:
        info = register_and_login(c)
        c.headers.update({"X-CSRF-Token": info["csrf"]})
        up = _upload(c, synth_dir, SyntheticCase(case_id=f"del_{uuid.uuid4().hex[:6]}", title="t", panels=["cbc"]))
        user_dir = Path(get_settings().local_storage_dir) / info["user_id"]
        assert user_dir.exists()
        assert c.request("DELETE", "/api/v1/account", json={"confirm": "DELETE"}).status_code == 204
        assert not user_dir.exists()
        assert c.post("/api/v1/auth/login", json={"email": info["email"], "password": info["password"]}).status_code == 401
        assert up["report"]["id"]


@pytest.mark.parametrize("stage", ["extract", "retrieve"])
def test_internal_stage_endpoint_idempotent(client, user_client, synth_dir, stage):
    up = _upload(user_client, synth_dir, SyntheticCase(case_id=f"n8n_{stage}_{uuid.uuid4().hex[:6]}", title="t", panels=["thyroid"]))
    jid = up["job"]["id"]
    h = {"Authorization": "Bearer test-internal-secret-0123456789"}
    r = client.post(f"/internal/v1/jobs/{jid}/stages/validate", headers=h).json()
    assert r["status"] == "done" and r["next_stage"] == "extract" and r["continue"] is True
    # Re-sending a finished stage is a no-op (n8n retry safety).
    again = client.post(f"/internal/v1/jobs/{jid}/stages/validate", headers=h).json()
    assert again["status"] == "noop"
    assert client.post(f"/internal/v1/jobs/{jid}/stages/bogus", headers=h).status_code == 404


def test_summary_present_and_view_kept_during_reanalysis(user_client, synth_dir):
    c = user_client
    up = _upload(c, synth_dir, SyntheticCase(case_id=f"keep_{uuid.uuid4().hex[:6]}", title="t", panels=["lft"],
                                             overrides={"alt": "88"}, flags={"alt": "H"}))
    assert run_to_completion(uuid.UUID(up["job"]["id"])).status == "completed"
    rid = up["report"]["id"]
    first = c.get(f"/api/v1/reports/{rid}/analysis").json()
    assert first["view"]["summary"]["overall"], "extractive summary must survive verification"
    r = c.post(f"/api/v1/reports/{rid}/context", json={"symptoms": [], "symptom_check_completed": True}).json()
    new_job = uuid.UUID(r["job_id"])
    while run_stage(new_job).stage != "safety":
        pass
    during = c.get(f"/api/v1/reports/{rid}/analysis").json()
    assert during["status"] == "preliminary" and during["reanalysis_in_progress"] is True
    assert during["view"]["summary"]["overall"] == first["view"]["summary"]["overall"]
    assert run_to_completion(new_job).status == "completed"
    after = c.get(f"/api/v1/reports/{rid}/analysis").json()
    assert after["status"] == "completed" and after["reanalysis_in_progress"] is False


def test_admin_endpoints_require_role_and_hide_patient_data(user_client):
    from app.models.tables import Profile

    c = user_client
    assert c.get("/api/v1/admin/system-health").status_code == 403
    with service_session() as s:
        s.get(Profile, uuid.UUID(c.info["user_id"])).role = "admin"
    health = c.get("/api/v1/admin/system-health")
    assert health.status_code == 200 and "jobs_by_status" in health.json()
    sources = c.get("/api/v1/admin/sources").json()["sources"]
    assert any(x["id"] == "medlineplus_lab_tests" and x["active_documents"] > 0 for x in sources)
    rules = c.get("/api/v1/admin/clinical-rules").json()
    assert rules and all(v["review_status"] == "synthetic_demonstration" for r in rules for v in r["versions"])
    docs = c.get("/api/v1/admin/documents", params={"limit": 5}).json()
    assert docs and "content" not in docs[0]
    assert c.get("/api/v1/admin/evaluations").status_code == 200
    # An admin still cannot read other users' reports.
    body = str(health.json()) + str(docs)
    assert "@example.com" not in body
    # Clinical approval requires the clinical_reviewer role.
    r = c.post(f"/api/v1/admin/documents/{docs[0]['id']}/review", json={"decision": "approved", "review_type": "clinical", "reviewer_label": "x y"})
    assert r.status_code == 403


def test_location_consent_not_recorded_when_search_unconfigured(user_client):
    from app.models.tables import Consent

    c = user_client
    r = c.post("/api/v1/medical-care/search", json={"care_type": "emergency", "latitude": 28.61, "longitude": 77.2, "location_consent": True})
    assert r.status_code == 503 and r.json()["error"]["code"] == "facility_search_not_configured"
    with service_session() as s:
        assert s.execute(select(Consent).where(Consent.user_id == uuid.UUID(c.info["user_id"]),
                                               Consent.consent_type == "location_use")).first() is None
