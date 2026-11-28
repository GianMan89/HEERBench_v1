"""Regression checks for fair, source-complete error assessment in the common corpus."""
import copy
import csv
import json
from pathlib import Path

import pytest

from heerbench.dataset import Dataset
from heerbench.judge import build_judge_request, score_judgement, JudgeValidationError
from heerbench.judge_validation import export_validation_package


ROOT = Path(__file__).resolve().parents[1]


def fixture():
    qid = "HB-C1-A001"
    q = {"question_id": qid, "case_id": "C1", "abf_stage": "A",
         "question": "What temperature is forecast for the exercise?",
         "expected_answer": "Minus 20 degrees Celsius is forecast.",
         "criteria": [{"criterion_id": qid + "-R1", "text": "States a forecast of minus 20 degrees Celsius.", "required": True}],
         "acceptable_alternatives": ["Equivalent wording."],
         "error_conditions": ["Materially contradicts or invents an established scenario fact."],
         "source_fidelity_error_id": qid + "-E1"}
    source = {"question_id": qid, "source_link_id": qid + "-DOC01", "doc_id": "C1:D01",
              "document_title": "Exercise forecast", "line_start": 1, "line_end": 2,
              "source_excerpt": "Forecast: minus 20 degrees Celsius.\nAuthorization is pending.",
              "scope": "complete_scenario_document"}
    answer = "Minus 20 degrees Celsius is forecast. Authorization has been granted."
    return q, source, answer


def judgement(req):
    return {"criterion_results": [{"criterion_id": req.criterion_ids[0], "verdict": "satisfied",
                                    "basis": "answer_text", "answer_quotes": ["Minus 20 degrees Celsius is forecast."],
                                    "source_link_ids": [req.payload["sources"][0]["source_link_id"]],
                                    "rationale": "The required forecast is stated."}],
            "error_results": [{"error_id": req.error_ids[0], "verdict": "error_present",
                               "basis": "answer_text", "answer_quotes": ["Authorization has been granted."],
                               "source_link_ids": [req.payload["sources"][0]["source_link_id"]],
                               "rationale": "The source says authorization is pending."}],
            "review_notes": ""}


def test_full_scenario_required_for_new_error_check():
    q, source, answer = fixture()
    short = {**source, "scope": "reference_excerpt"}
    with pytest.raises(ValueError, match="complete model-visible scenario"):
        build_judge_request(q, answer, [short])
    assert build_judge_request(q, answer, [source]).payload["error_checks"][0]["category"] == "source_fidelity"


def test_extra_false_claim_is_separate_from_positive_coverage():
    q, source, answer = fixture()
    req = build_judge_request(q, answer, [source])
    score = score_judgement(judgement(req), req)
    assert score["criterion_score"] == 1.0
    assert score["fully_correct"] is False
    assert score["has_error"] is True
    assert score["source_fidelity_error"] is True
    assert score["negative_error_rate"] is None


@pytest.mark.parametrize("change", ["omission", "no_source", "unknown_source", "paraphrased_quote"])
def test_source_fidelity_error_requires_auditable_support(change):
    q, source, answer = fixture()
    req = build_judge_request(q, answer, [source])
    result = judgement(req)
    error = result["error_results"][0]
    if change == "omission":
        error.update(basis="omission", answer_quotes=[])
    elif change == "no_source":
        error["source_link_ids"] = []
    elif change == "unknown_source":
        error["source_link_ids"] = ["not-supplied"]
    else:
        error["answer_quotes"] = ["Permission is approved."]
    with pytest.raises(JudgeValidationError):
        score_judgement(result, req)


def test_ambiguous_source_fidelity_is_unscorable_not_a_false_error():
    q, source, answer = fixture()
    req = build_judge_request(q, answer, [source])
    result = judgement(req)
    result["error_results"][0].update(verdict="unscorable", basis="ambiguity", answer_quotes=[],
                                      rationale="Source status cannot be resolved.")
    score = score_judgement(result, req)
    assert score["source_fidelity_error"] is None
    assert score["judge_status"] == "unscorable"
    assert score["scoreable"] is False


def test_dataset_exposes_complete_unchanged_model_visible_documents_only():
    dataset = Dataset(ROOT / "data/heerbench_v1")
    for case in sorted(dataset.packets):
        q = next(q for q in dataset.questions if q["case_id"] == case)
        sources = dataset.judge_sources(q["question_id"])
        complete = [s for s in sources if s.get("scope") == "complete_scenario_document"]
        documents = [d for d in dataset.documents if d["case_id"] == case
                     and d.get("model_visible", True)]
        assert len(complete) == len(documents)
        assert {s["source_excerpt"] for s in complete} == {d["text"] for d in documents}
        assert all(s["source_excerpt"] in dataset.packets[case] for s in complete)
    for q in dataset.questions:
        assert q["source_fidelity_error_id"] == f"{q['question_id']}-E{len(q['error_conditions'])}"


def test_human_panel_has_identical_full_sources_and_refuses_overwrite(tmp_path):
    q, source, answer = fixture()
    selection = {"development": [{"task_id": "t1", "text": answer}], "heldout": [],
                 "assignment": [{"task_id": "t1", "question_id": q["question_id"],
                                  "blind_answer_id": "ANS-001", "split": "development"}]}
    output = tmp_path / "review"
    export_validation_package(selection, {q["question_id"]: q}, [source], [], output)
    doc = output / "source_documents/C1_D01.md"
    assert doc.read_text(encoding="utf-8") == source["source_excerpt"]
    packet = json.loads((output / "answers_blinded.jsonl").read_text(encoding="utf-8"))
    assert packet["sources"][0]["source_excerpt"] == source["source_excerpt"]
    with (output / "reviewer_1.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 2 and all(not r["verdict"] for r in rows)
    before = {str(p.relative_to(output)): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        export_validation_package(selection, {q["question_id"]: q}, [source], [], output)
    after = {str(p.relative_to(output)): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    assert before == after
