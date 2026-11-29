"""Offline dispatch tests: retries correct protocol failures, never substantive labels."""
from dataclasses import asdict
import json
from decimal import Decimal

import pytest

from heerbench.cost_estimation import measured_charge_completeness
from heerbench.judge import mock_judgement, MAX_JUDGE_ATTEMPTS
from heerbench.providers import GenerationRequest, GenerationResponse, TokenUsage
from heerbench.providers.base import BatchHandle, BatchStatus
from heerbench.runner import Runner
from heerbench.store import Store
from heerbench.util import canonical
from test_judge import request, valid_pass


class FakeJudge:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.requests = []
        self.batches = {}

    def generate(self, req):
        self.requests.append(req.to_dict())
        text = next(self.answers)
        return GenerationResponse(req.request_id, text, req.model, req.model,
                                  'fake', 'stop', TokenUsage(input_tokens=100, output_tokens=20),
                                  {'text': text}, 0.01, 'frozen')

    def estimate_batch_bytes(self, requests):
        return len(canonical([r.to_dict() for r in requests]).encode())

    def submit_batch(self, requests, label):
        self.batches[label] = requests
        return BatchHandle('fake', label, [r.request_id for r in requests], {}, {})

    def poll_batch(self, handle):
        return BatchStatus(handle.batch_id, 'completed', {})

    def collect_batch(self, handle, requests):
        return [{'request_id': rid, 'status': 'succeeded', 'response': self.generate(requests[rid])}
                for rid in handle.request_ids]

    def close(self):
        pass


def fixture_runner(tmp_path, monkeypatch, answers, transport='sync'):
    contract = request()
    runner = Runner.__new__(Runner)
    runner.root = tmp_path
    runner.store = Store(tmp_path)
    runner.cfg = {'is_mock': False, 'execution': {'transport': transport, 'max_attempts': 3,
                   'max_cost_usd': None, 'batch_max_requests': 100, 'batch_max_bytes': 10**7},
                  'judge_models': [{'id': 'judge', 'model': 'judge', 'kind': 'openai_responses',
                                    'base_url': 'https://example.invalid', 'max_context_tokens': 1000000,
                                    'pricing': {'standard': {'input': '1', 'output': '2'},
                                                'batch': {'input': '1', 'output': '2'}}}], 'models': []}
    fake = FakeJudge(answers)
    runner.factory = lambda cfg: fake
    runner.providers = {}
    monkeypatch.setattr('heerbench.runner.validate_credentials', lambda model: None)
    plan = {'request_id': 'j1', 'model_id': 'target', 'executor_id': 'judge',
            'condition': 'E1', 'question_id': 'HB-C1-A001', 'repetition': 1,
            'judge_role': 'calibration', 'parent_request_ids': [],
            'judge_contract_blob': runner.store.put_blob(canonical(asdict(contract)))}
    runner.store.add(plan, 'judge')
    req = GenerationRequest('j1', 'judge', contract.system, '', contract.user_text)
    runner.store.update('j1', 'pending', request=runner.store.pack_request(req.to_dict()))
    return runner, fake


def malformed_evidence():
    c = request()
    missing = valid_pass(c)
    missing['criterion_results'][0]['answer_evidence_ids'] = []
    wrong = valid_pass(c)
    wrong['criterion_results'][0]['answer_evidence_ids'] = ['L999999']
    return canonical(missing), canonical(wrong)


@pytest.mark.parametrize('transport', ['sync', 'batch'])
def test_two_protocol_failures_then_valid(tmp_path, monkeypatch, transport):
    missing, wrong = malformed_evidence()
    final = canonical(valid_pass(request()))
    r, fake = fixture_runner(tmp_path, monkeypatch, [missing, wrong, final], transport)
    try:
        for _ in range(4):
            r.step('judge')
            if r.store.get('j1')['state'] == 'succeeded':
                break
        row = r.store.get('j1')
        assert row['state'] == 'succeeded'
        assert row['attempts'] == MAX_JUDGE_ATTEMPTS == 3
        history = row['result']['judge_attempt_history']
        assert [a['status'] for a in history] == ['invalid', 'invalid', 'succeeded']
        assert [a['response']['text'] for a in history] == [missing, wrong, final]
        assert 'requires an evidence ID' in history[0]['error']['message']
        assert 'invalid answer evidence IDs' in history[1]['error']['message']
        assert row['result']['score']['fully_correct'] is True
        assert row['error'] is None
        assert len(fake.requests) == 3 and fake.requests[0] == fake.requests[1] == fake.requests[2]
        report = measured_charge_completeness([row])
        assert report['accounted_response_count'] == 3
        assert report['complete_for_recorded_attempts'] is True
        assert Decimal(report['total_usd']) == sum(Decimal(a['response']['cost']['total_usd']) for a in history)
        r.step('judge')
        assert len(fake.requests) == 3
        assert json.loads((tmp_path/'judgements.jsonl').read_text())['response']['judge_attempt_history'] == history
    finally:
        r.close()


def test_three_invalid_responses_stop_and_keep_every_attempt(tmp_path, monkeypatch):
    r, fake = fixture_runner(tmp_path, monkeypatch, ['', '{}', 'not JSON'])
    try:
        r.step('judge')
        row = r.store.get('j1')
        assert row['state'] == 'failed' and row['attempts'] == 3
        assert row['error']['kind'] == 'judge_protocol_error'
        assert len(row['result']['judge_attempt_history']) == 3
        assert 'score' not in row['result']
        with pytest.raises(ValueError, match='attempt limit'):
            r.recover(['j1'], 'not a transport failure')
        r.step('judge')
        assert len(fake.requests) == 3
    finally:
        r.close()


@pytest.mark.parametrize('unscorable', [False, True])
def test_valid_adverse_or_unscorable_not_retried(tmp_path, monkeypatch, unscorable):
    c = request()
    data = mock_judgement(c) if unscorable else valid_pass(c)
    if not unscorable:
        data['criterion_results'][0].update(verdict='not_satisfied', basis='omission', answer_evidence_ids=[])
    r, fake = fixture_runner(tmp_path, monkeypatch, [canonical(data)])
    try:
        r.step('judge')
        row = r.store.get('j1')
        assert row['state'] == ('unscorable' if unscorable else 'succeeded')
        assert row['attempts'] == 1 and len(fake.requests) == 1
        assert len(row['result']['judge_attempt_history']) == 1
    finally:
        r.close()
