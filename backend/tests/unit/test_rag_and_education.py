from app.ai.schemas import EducationItem, InterpretationDraft
from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.safety import get_rules
from app.core.db import service_session
from app.education.engine import build_education
from app.medical_rag.connectors.base import FetchedDocument, Section
from app.medical_rag.query_builder import build_queries
from app.medical_rag.retrieval import RetrievalConfig, RetrievalQuery, retrieve, rrf_fuse
from app.medical_rag.text import chunk_document, detect_tests, document_hash
from app.schemas.domain import NormalizedResult, PatientContext, SafetyAssessment, Urgency


def nr(code, interp, status="verified", value=1.0, category=None):
    a = get_catalog().analytes[code]
    return NormalizedResult(id=f"id-{code}", analyte_code=code, normalized_name=a.name(), category=category or a.category,
                            original_name=a.name(), raw_value_text=str(value), value_numeric=value, value_normalized=value,
                            unit_normalized=a.canonical_unit, interpretation=interp, verification_status=status)


def test_rrf_fusion_prefers_items_ranked_by_both():
    scores = rrf_fuse([["a", "b", "c"], ["b", "d"]], k=60)
    assert max(scores, key=scores.get) == "b"


def test_chunking_respects_size_overlap_and_tests():
    paras = [f"Hemoglobin paragraph {i} " + "word " * 60 + "." for i in range(12)]
    doc = FetchedDocument(source_id="s", external_id="x", title="Hemoglobin Test", url="u",
                          sections=[Section("What do the results mean?", "\n".join(paras))], associated_tests=["hemoglobin"])
    chunks = chunk_document(doc, get_catalog(), chunk_tokens=200, overlap_tokens=40)
    assert len(chunks) > 3
    assert all(c.token_count <= 260 for c in chunks)
    assert all("hemoglobin" in c.associated_tests for c in chunks)
    assert chunks[1].content.split("\n")[0] in chunks[0].content  # overlap carried
    assert document_hash(doc) == document_hash(doc)


def test_detect_tests_whole_word():
    found = detect_tests("High ALT and AST levels with normal TSH. Potassium was fine.", get_catalog())
    assert {"alt", "ast", "tsh", "potassium"} <= found
    assert "creatinine" not in found


def test_query_builder_uses_only_verified_findings_and_patterns():
    results = [nr("hemoglobin", "below_range"), nr("mcv", "below_range"), nr("ldl_cholesterol", "above_range"),
               nr("potassium", "above_range", status="conflict")]
    qs = build_queries(results, get_catalog())
    ids = [q.id for q in qs]
    assert "pattern:microcytic_low_hb" in ids and "pattern:lipids_high" in ids
    assert not any("potassium" in q.id for q in qs)  # unverified value never drives retrieval
    assert all("@" not in q.text for q in qs)


def test_hybrid_retrieval_returns_relevant_or_insufficient():
    with service_session() as s:
        ok = retrieve(s, RetrievalQuery(id="t", text="What does a high ALT blood test result mean?", terms=["ALT", "SGPT"],
                                        target_tests=["alt"], purpose="explain_abnormal"))
        assert ok.status == "ok" and any("alt" in p.associated_tests for p in ok.passages)
        assert all(p.review_status in ("source_verified", "clinician_approved") for p in ok.passages)
        none = retrieve(s, RetrievalQuery(id="t2", text="quantum chromodynamics lattice gauge", terms=["chromodynamics"],
                                          target_tests=["alt"], purpose="debug"), RetrievalConfig(use_vector=False))
        assert none.status == "insufficient_evidence" and not none.passages


def _safety(urgency):
    return SafetyAssessment(urgency=urgency, state_number=2, recommended_action="", headline="", ruleset_version="t",
                            rules_review_status="synthetic_demonstration")


def test_education_contraindications_and_supplements_filtered():
    draft = InterpretationDraft(overall_summary="", plain_language_explanation="", education=[
        EducationItem(category="foods_to_consider", text="Eat potassium-rich foods such as bananas.", evidence_ids=["E1"]),
        EducationItem(category="foods_to_consider", text="Choose whole grains and vegetables.", evidence_ids=["E1"]),
        EducationItem(category="precautions", text="Take an iron supplement of 65 mg.", evidence_ids=["E1"]),
    ])
    results = [nr("creatinine", "above_range", value=2.4)]
    plan = build_education(draft, results, PatientContext(), _safety(Urgency.non_emergency_review), get_rules(), "en",
                           {"E1": {"title": "t", "organization": "o"}})
    texts = [i["text"] for i in plan.sections["foods_to_consider"]]
    assert texts == ["Choose whole grains and vegetables."]
    reasons = {s["reason"] for s in plan.suppressed}
    assert "contraindicated:kidney" in reasons and "medication_or_supplement" in reasons
    assert plan.sections["precautions"][0]["kind"] == "deterministic_caution"


def test_diet_hidden_during_emergency():
    draft = InterpretationDraft(overall_summary="", plain_language_explanation="", education=[
        EducationItem(category="lifestyle", text="Get regular physical activity.", evidence_ids=["E1"])])
    plan = build_education(draft, [], PatientContext(), _safety(Urgency.potential_emergency), get_rules(), "en", {})
    assert not plan.show_diet_lifestyle and plan.sections["lifestyle"] == []
    assert plan.sections["warning_signs"]
