"""Judge caching keeps the complete evidence and shares no answer or verdict."""
import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from heerbench.dataset import Dataset
from heerbench.judge import (JudgeValidationError, SYSTEM_PROMPT,
                            build_judge_api_request, build_judge_request,
                            validate_judgement)
from heerbench.providers import AnthropicProvider, OpenAIResponsesProvider

from test_judge import fixture, valid_pass


@pytest.fixture(scope="module")
def dataset():
    return Dataset(Path(__file__).resolve().parents[1] / "data/heerbench_v1")


def corpus_contract(dataset, question, candidate="UNIT TEST candidate only."):
    qid = question["question_id"]
    return build_judge_request(question, candidate, dataset.judge_sources(qid),
                               dataset.for_question(dataset.errors, qid),
                               dataset.for_question(dataset.local_errors, qid))


def test_all_scenarios_share_prefix_across_questions_and_candidates(dataset):
    prefixes = []
    for case in sorted(dataset.packets):
        questions = [q for q in dataset.questions if q["case_id"] == case]
        first = corpus_contract(dataset, questions[0])
        other_question = corpus_contract(dataset, questions[-1])
        other_answer = corpus_contract(dataset, questions[0], "Different UNIT TEST candidate.")
        requests = [build_judge_api_request(c, str(i), "fixture", 4096)
                    for i, c in enumerate((first, other_question, other_answer))]
        assert requests[0].prefix
        assert len({r.prefix for r in requests}) == 1
        assert len({r.task for r in requests}) == 3
        assert first.prompt_hash != other_answer.prompt_hash
        assert set(json.loads(requests[0].prefix)) == {"complete_scenario_documents"}
        prefixes.append(requests[0].prefix)
    assert len(set(prefixes)) == len(dataset.packets)


def test_wire_split_preserves_every_source_and_validation_contract(dataset):
    # C11 also has evaluator-only expert references: those must stay in the task.
    question = next(q for q in dataset.questions if q["case_id"] == "C11")
    contract = corpus_contract(dataset, question)
    original_payload = copy.deepcopy(contract.payload)
    original_hash = contract.prompt_hash
    request = build_judge_api_request(contract, "fixture", "fixture", 4096)
    documents = json.loads(request.prefix)["complete_scenario_documents"]
    task = json.loads(request.task)
    assert task["required_response_schema"] == contract.response_schema
    reconstructed = task["evaluation"]
    for source in reconstructed["sources"]:
        if source["scope"] == "complete_scenario_document":
            assert "source_excerpt" not in source
            source["source_excerpt"] = documents[source["doc_id"]]
    assert "".join(line["text"] for line in reconstructed["candidate_answer"]) == original_payload["candidate_answer"]
    assert reconstructed == contract.wire_payload
    assert contract.payload == original_payload
    assert contract.prompt_hash == original_hash
    assert any(s["scope"] == "authoritative_reference" for s in contract.payload["sources"])

    result = valid_pass(contract)
    full_source = next(s for s in contract.payload["sources"]
                       if s["scope"] == "complete_scenario_document")
    fidelity_id = question["source_fidelity_error_id"]
    finding = next(r for r in result["error_results"] if r["error_id"] == fidelity_id)
    finding.update(verdict="error_present", basis="answer_text",
                   answer_evidence_ids=list(contract.evidence_text),
                   source_link_ids=[full_source["source_link_id"]])
    validate_judgement(result, contract)
    finding["answer_evidence_ids"] = ["L999999"]
    with pytest.raises(JudgeValidationError, match="evidence IDs"):
        validate_judgement(result, contract)


def test_excerpt_only_contract_retains_inline_sources():
    question, sources, errors = fixture()
    contract = build_judge_request(question, "UNIT TEST candidate.", sources, errors)
    request = build_judge_api_request(contract, "fixture", "fixture", 4096)
    assert request.prefix == ""
    assert json.loads(request.task)["evaluation"] == contract.wire_payload


def test_duplicate_document_id_cannot_hide_conflicting_text():
    question, sources, errors = fixture()
    sources[0]["scope"] = "complete_scenario_document"
    duplicate = {**sources[0], "source_link_id": "other-source-link",
                 "source_excerpt": "Contradictory replacement document."}
    contract = build_judge_request(question, "UNIT TEST candidate.", sources + [duplicate], errors)
    with pytest.raises(ValueError, match="Conflicting complete scenario text"):
        build_judge_api_request(contract, "fixture", "fixture", 4096)


@pytest.mark.parametrize("provider_class,model,ttl", [
    (OpenAIResponsesProvider, "gpt-6-luna", "30m"),
    (AnthropicProvider, "claude-haiku-5-5", "1h"),
])
def test_judge_cache_breakpoint_reaches_sync_and_batch(dataset, provider_class, model, ttl):
    contract = corpus_contract(dataset, dataset.questions[0])
    request = build_judge_api_request(contract, "fixture", model, 4096)
    provider = provider_class({"model": model, "cache": {"mode": "explicit", "ttl": ttl}})
    submitted = {}

    def fixture_http(method, path, **kwargs):
        assert method == "POST"
        if path == "/files":
            content = kwargs["files"]["file"][1].decode("utf-8")
            submitted["batch"] = json.loads(content)["body"]
            return {"id": "fixture-upload"}
        if path == "/batches":
            return {"id": "fixture-batch"}
        if path == "/messages/batches":
            submitted["batch"] = kwargs["json"]["requests"][0]["params"]
            return {"id": "fixture-batch"}
        submitted["sync"] = kwargs["json"]
        if path == "/responses":
            return {"model": model, "status": "completed", "output": [],
                    "usage": {"input_tokens": 10, "output_tokens": 0,
                              "input_tokens_details": {"cached_tokens": 0}}}
        assert path == "/messages"
        return {"model": model, "stop_reason": "end_turn", "content": [],
                "usage": {"input_tokens": 10, "output_tokens": 0}}

    # Exercise both public transport entry points without credentials or network.
    with patch.object(provider, "_json", side_effect=fixture_http):
        provider.generate(request)
        provider.submit_batch([request])
    assert submitted["sync"] == submitted["batch"]
    body = submitted["sync"]
    if provider_class is OpenAIResponsesProvider:
        blocks = body["input"][-1]["content"]
        assert body["prompt_cache_options"] == {"mode": "explicit", "ttl": ttl}
        assert blocks[0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
        assert "prompt_cache_breakpoint" not in blocks[1]
    else:
        blocks = body["messages"][0]["content"]
        assert blocks[0]["cache_control"] == {"type": "ephemeral", "ttl": ttl}
        assert "cache_control" not in blocks[1]
    assert blocks[0]["text"] == request.prefix
    assert blocks[1]["text"] == request.task


def test_packaged_prompt_matches_protocol_default():
    prompt = Path(__file__).resolve().parents[1] / "prompts/judge_system.txt"
    assert prompt.read_text(encoding="utf-8") == SYSTEM_PROMPT
