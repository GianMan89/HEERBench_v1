"""Original answer text, not model-reproduced quotes, is the evidence source."""
import copy
import json

import pytest
from jsonschema import Draft202012Validator

from heerbench.judge import (JudgeValidationError, build_judge_api_request,
                             build_judge_request, validate_judgement, score_judgement)
from test_judge import fixture, valid_pass


def contract_for(text):
    q, s, e = fixture()
    return build_judge_request(q, text, s, e)


def test_lossless_numbering_and_derived_quotes_with_markdown_unicode_crlf():
    text = "**Not confirmed**.\r\n\r\n  *  ‘Needs’ verification — e.g. 20 °C.\n\t\nLast line"
    contract = contract_for(text)
    wire = json.loads(build_judge_api_request(contract, "r", "m", 16384).task)["evaluation"]
    assert "".join(line["text"] for line in wire["candidate_answer"]) == text
    assert list(contract.evidence_text) == ["L1", "L3", "L5"]
    assert wire["candidate_answer"][1] == {"evidence_id": None, "text": "\r\n"}
    result = valid_pass(contract)
    result["criterion_results"][0]["answer_evidence_ids"] = ["L3", "L1"]
    Draft202012Validator(contract.response_schema).validate(result)
    normalized = validate_judgement(json.dumps(result, ensure_ascii=False), contract)
    assert normalized["criterion_results"][0]["answer_quotes"] == [
        "  *  ‘Needs’ verification — e.g. 20 °C.\n", "**Not confirmed**.\r\n"]
    assert validate_judgement(normalized, contract) == normalized
    assert score_judgement(normalized, contract)["fully_correct"]
    assert "answer_quotes" not in result["criterion_results"][0]
    assert contract.payload["candidate_answer"] == text


@pytest.mark.parametrize("ids", [["L2"], ["L999"], ["L1", "L1"], [None], [1], [], "L1"])
def test_missing_unknown_duplicate_and_blank_evidence_rejected(ids):
    contract = contract_for("first\n\nsecond")
    result = valid_pass(contract)
    result["criterion_results"][0]["answer_evidence_ids"] = ids
    with pytest.raises(JudgeValidationError):
        validate_judgement(result, contract)


def test_omissions_and_empty_answer_need_no_evidence():
    contract = contract_for(" \r\n\t")
    result = valid_pass(contract)
    for row in result["criterion_results"]:
        row.update(verdict="not_satisfied", basis="omission", answer_evidence_ids=[])
    Draft202012Validator(contract.response_schema).validate(result)
    normalized = validate_judgement(result, contract)
    assert all(row["answer_quotes"] == [] for row in normalized["criterion_results"])
    assert score_judgement(normalized, contract)["criterion_score"] == 0


def test_provider_cannot_inject_quotes_and_stored_quotes_are_checked():
    contract = contract_for("original line")
    valid = valid_pass(contract)
    normalized = validate_judgement(valid, contract)
    with pytest.raises(JudgeValidationError, match="record shape"):
        validate_judgement(json.dumps(normalized), contract)
    tampered = copy.deepcopy(normalized)
    tampered["criterion_results"][0]["answer_quotes"] = ["invented quote"]
    with pytest.raises(JudgeValidationError, match="Stored quotations differ"):
        validate_judgement(tampered, contract)
