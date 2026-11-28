"""The authoritative solution is evaluator input, never hidden generator context."""
from pathlib import Path

import pytest

from heerbench.dataset import Dataset
from heerbench.judge import build_judge_request, score_judgement, JudgeValidationError
from test_source_fidelity import fixture, judgement


ROOT = Path(__file__).resolve().parents[1]


def authoritative_request():
    question, visible, answer = fixture()
    question['reference_policy'] = 'authoritative_solution'
    authority = {**visible, 'source_link_id': question['question_id'] + '-AUTH01',
                 'doc_id': 'C1:D101', 'document_title': 'Authoritative training solution',
                 'scope': 'authoritative_reference',
                 'source_excerpt': 'The supplied expert determination is retained.'}
    return build_judge_request(question, answer, [visible, authority])


def test_authoritative_policy_and_source_role_are_explicit():
    request = authoritative_request()
    assert request.payload['reference_policy'] == 'authoritative_solution'
    assert request.payload['sources'][1]['scope'] == 'authoritative_reference'
    assert 'Do not replace it with another tactical solution' in request.system
    assert 'not part of the model-visible scenario' in request.system


def test_factual_error_cannot_use_only_evaluator_material_as_model_visible_support():
    request = authoritative_request()
    result = judgement(request)
    result['error_results'][0]['source_link_ids'] = [request.payload['sources'][1]['source_link_id']]
    with pytest.raises(JudgeValidationError, match='model-visible source link'):
        score_judgement(result, request)
    result['error_results'][0]['source_link_ids'].append(request.payload['sources'][0]['source_link_id'])
    assert score_judgement(result, request)['source_fidelity_error'] is True


def test_unknown_reference_policy_is_not_silently_accepted():
    question, source, answer = fixture()
    question['reference_policy'] = 'accept_any_plausible_plan'
    with pytest.raises(ValueError, match='Unknown reference policy'):
        build_judge_request(question, answer, [source])


def test_c11_authority_is_separate_from_all_complete_model_visible_documents():
    dataset = Dataset(ROOT / 'data/heerbench_v1')
    questions = [q for q in dataset.questions if q['case_id'] == 'C11']
    assert questions
    hidden = {f"C11:D{d['doc_order']:02}" for d in dataset.documents
              if d['case_id'] == 'C11' and not d.get('model_visible', True)}
    assert hidden
    for question in questions:
        assert question['reference_policy'] == 'authoritative_solution'
        sources = dataset.judge_sources(question['question_id'])
        complete = {s['doc_id'] for s in sources if s['scope'] == 'complete_scenario_document'}
        assert complete and complete.isdisjoint(hidden)
        for source in sources:
            if source['doc_id'] in hidden:
                assert source['scope'] == 'authoritative_reference'
        request = build_judge_request(question, 'A test-only candidate answer.', sources,
                                      dataset.for_question(dataset.errors, question['question_id']),
                                      dataset.for_question(dataset.local_errors, question['question_id']))
        assert request.payload['reference_policy'] == 'authoritative_solution'
    hidden_document = next(d for d in dataset.documents
                           if d['case_id'] == 'C11' and not d.get('model_visible', True))
    dataset.packets['C11'] += '\n' + hidden_document['text']
    with pytest.raises(ValueError, match='evaluator-only document appears'):
        dataset.validate()


def test_authority_policy_requires_actual_authority_provenance():
    dataset = Dataset(ROOT / 'data/heerbench_v1')
    question = next(q for q in dataset.questions if q['case_id'] == 'C1')
    question['reference_policy'] = 'authoritative_solution'
    with pytest.raises(ValueError, match='requires an authoritative source reference'):
        dataset.validate()


def test_runtime_validation_rejects_invalid_excerpts_and_disconnected_nodes():
    dataset = Dataset(ROOT / 'data/heerbench_v1')
    original = dataset.sources[0]['source_excerpt']
    dataset.sources[0]['source_excerpt'] += '\nNOT IN THE SOURCE'
    with pytest.raises(ValueError, match='does not match'):
        dataset.validate()
    dataset.sources[0]['source_excerpt'] = original
    chain = dataset.chains[0]
    extra = next(q for q in dataset.questions if q['case_id'] == chain['case_id']
                 and q['abf_stage'] == 'A' and q['question_id'] not in chain['a_ids'])
    chain['a_ids'].append(extra['question_id'])
    with pytest.raises(ValueError, match='must contribute'):
        dataset.validate()
