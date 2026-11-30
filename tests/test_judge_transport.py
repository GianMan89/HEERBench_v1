"""Offline test of partial cancellation and synchronous recovery."""
from dataclasses import replace
import httpx
import pytest
from heerbench.cli import parser
from heerbench.providers import OpenAIResponsesProvider, ProviderError
from heerbench.providers.base import BatchHandle
from heerbench.util import canonical
from test_judge import request, valid_pass
from test_judge_retries import fixture_runner
from test_providers import oa_response


def setup_switch(tmp_path, monkeypatch):
    r, _ = fixture_runner(tmp_path, monkeypatch, [], transport='batch')
    monkeypatch.setattr(OpenAIResponsesProvider, '_headers', lambda self: {})
    first = r.store.get('j1')
    req = r.request(first)
    for i in range(2, 7):
        rid = f'j{i}'
        r.store.add({**first['plan'], 'request_id': rid}, 'judge')
        r.store.update(rid, 'pending', request=r.store.pack_request(replace(req, request_id=rid).to_dict()))
    state = {'status': 'in_progress', 'bad_counts': False}
    calls = []
    final = canonical(valid_pass(request()))
    def backend(http):
        calls.append((http.method, http.url.path))
        if http.method == 'GET' and http.url.path.endswith('/batches/b1'):
            return httpx.Response(200, json={'id': 'b1', 'status': state['status'],
                'request_counts': {'total': 5, 'completed': 2 if state['bad_counts'] else 1, 'failed': 2},
                'output_file_id': 'out' if state['status'] == 'cancelled' else None,
                'error_file_id': 'err' if state['status'] == 'cancelled' else None})
        if http.method == 'POST' and http.url.path.endswith('/batches/b1/cancel'):
            state['status'] = 'cancelling'
            return httpx.Response(200, json={'id':'b1', 'status': 'cancelling'})
        if http.url.path.endswith('/files/out/content'):
            return httpx.Response(200, text=canonical({'custom_id': inverse['j1'],
                'response': {'status_code': 200, 'body': oa_response('judge', final)}}))
        if http.url.path.endswith('/files/err/content'):
            return httpx.Response(200, text='\n'.join(canonical(x) for x in [
                {'custom_id': inverse['j2'], 'response': None, 'error': {'code': 'batch_cancelled'}},
                {'custom_id': inverse['j4'], 'response': {'status_code': 400, 'body': {'error': 'invalid'}}}]))
        if http.method == 'POST' and http.url.path.endswith('/responses'):
            return httpx.Response(200, json=oa_response('judge', final))
        raise AssertionError((http.method, str(http.url)))
    provider = OpenAIResponsesProvider(r.cfg['judge_models'][0], client=httpx.Client(transport=httpx.MockTransport(backend)))
    r.factory = lambda cfg: provider
    ids = [f'j{i}' for i in range(1, 6)]
    requests = [r.request(r.store.get(i)) for i in ids]
    custom, hashes = provider._batch_maps(requests)
    inverse = {v:k for k,v in custom.items()}
    handle = BatchHandle('openai_responses', 'b1', ids, custom, hashes)
    r.store.batch('s1', 'judge', 'judge', 'submitted', ids, handle.to_dict())
    for i in ids:
        r.store.update(i, 'submitted', attempt=True)
    for _ in range(2): r.store.update('j5', 'submitted', attempt=True)
    r.store.add({**first['plan'], 'request_id': 'generation-untouched'}, 'generation')
    r.store.batch('gen', 'target', 'generation', 'submitted', ['generation-untouched'],
                  BatchHandle('openai_responses', 'gen', ['generation-untouched'], {}, {}).to_dict())
    return r, state, calls


def test_cancel_then_resume_preserves_results_and_retry_limit(tmp_path, monkeypatch):
    r, state, calls = setup_switch(tmp_path, monkeypatch)
    frozen = canonical(r.cfg)
    before = {x['id']: x['request'] for x in r.store.rows('judge')}
    try:
        assert r.step('judge', cancel_batches=True)['judge'] == {'submitted':5, 'pending':1}
        assert state['status'] == 'cancelling'
        r.step('judge', cancel_batches=True)
        assert sum(p.endswith('/cancel') for _,p in calls) == 1
        assert r.step('judge', transport='standard')['judge'] == {'submitted':5, 'pending':1}
        assert not any(p.endswith('/responses') for _,p in calls)
        state['status'] = 'cancelled'
        assert r.step('judge', cancel_batches=True)['judge'] == {'succeeded':1,'pending':3,'failed':2}
        collected = r.store.get('j1')
        assert collected['result']['execution_mode'] == 'batch'
        assert r.store.get('j4')['error']['http_status'] == 400
        assert r.store.get('j5')['attempts'] == 3
        assert r.store.get('j5')['error']['kind'] == 'batch_unfinished'
        assert r.store.batches('judge')[0]['state'] == 'collected'
        assert r.store.batches('generation')[0]['state'] == 'submitted'
        assert r.step('judge', transport='standard', concurrency=2)['judge'] == {'succeeded':4,'failed':2}
        assert r.store.get('j1') == collected
        assert all(r.store.get(i)['result']['execution_mode'] == 'standard' for i in ['j2','j3','j6'])
        assert [r.store.get(i)['attempts'] for i in ['j1','j2','j3','j4','j5','j6']] == [1,2,2,1,3,1]
        assert canonical(r.cfg) == frozen
        assert {x['id']:x['request'] for x in r.store.rows('judge')} == before
        assert sum(p.endswith('/responses') for _,p in calls) == 3
        r.step('judge', transport='standard')
        assert sum(p.endswith('/responses') for _,p in calls) == 3
    finally:
        r.close()


def test_cancelled_count_mismatch_stops_before_recovery(tmp_path, monkeypatch):
    r,state,calls = setup_switch(tmp_path, monkeypatch)
    try:
        state.update(status='cancelled', bad_counts=True)
        with pytest.raises(ProviderError, match='disagree'):
            r.step('judge', transport='standard')
        assert r.status()['judge'] == {'submitted':5, 'pending':1}
        assert r.store.batches('judge')[0]['state'] == 'collecting'
        assert not any(p.endswith('/responses') for _,p in calls)
    finally:
        r.close()


def test_transport_controls_cli():
    args = parser().parse_args(['judge','--study','test','--resume-only','--transport','standard','--concurrency','10'])
    assert args.transport == 'standard' and args.concurrency == 10 and args.resume_only
    assert parser().parse_args(['judge','--study','test','--cancel-batches']).cancel_batches
    assert parser().parse_args(['judge','--study','test']).transport is None
