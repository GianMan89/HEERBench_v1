"""Parallel standard requests keep the journal single-writer and parents committed."""
import json
import signal
import threading
import time
from collections import Counter

import httpx
import pytest

from heerbench.cli import parser
from heerbench.runner import Runner
from test_batch_runner import data, run_fixture, FakeProvider, FakeHTTPBackend


class ConcurrentBackend(FakeHTTPBackend):
    def __init__(self, plan):
        super().__init__()
        self.plan = {p['request_id']: p for p in plan}
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0
        self.finished = set()
        self.attempts = Counter()
        self.reject_once = None
        self.stop_after = None
        self.barrier = None

    def __call__(self, request):
        if request.url.path != '/responses':
            return super().__call__(request)
        body = json.loads(request.content)
        rid = body['request_id']
        with self.lock:
            parents = self.plan[rid]['parent_request_ids']
            assert set(parents) <= self.finished
            if parents:
                preceding = json.loads(body['task'])['preceding_analytical_outputs']
                assert [x['answer'] for x in preceding] == ['GENERATED:' + p for p in parents]
            self.active += 1
            self.peak = max(self.active, self.peak)
            self.attempts[rid] += 1
            initial = sum(self.attempts.values())
            fail = rid == self.reject_once and self.attempts[rid] == 1
            if self.stop_after and sum(self.attempts.values()) == self.stop_after:
                # Invoke the installed stop handler; no external signal necessary.
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
        try:
            if self.barrier is not None and initial <= self.barrier.parties:
                self.barrier.wait(timeout=10)
            time.sleep(0.04)
            if fail:
                return httpx.Response(429, json={'error': 'test quota'}, headers={'retry-after': '0'})
            with self.lock:
                self.finished.add(rid)
            return httpx.Response(200, json=self.response(body))
        finally:
            with self.lock:
                self.active -= 1


def setup_parallel(tmp_path, data, monkeypatch, kind='openai_compatible'):
    dest, _, _ = run_fixture(tmp_path, data, monkeypatch, kind=kind)
    plan = [json.loads(l) for l in (dest/'plan.jsonl').read_text().splitlines()]
    backend = ConcurrentBackend(plan)
    return dest, backend, lambda cfg: FakeProvider(cfg, backend)


@pytest.mark.parametrize('kind', ['openai_compatible', 'gemini'])
def test_parallel_resume_and_dependencies(tmp_path, data, monkeypatch, kind):
    dest, backend, factory = setup_parallel(tmp_path, data, monkeypatch, kind)
    frozen = {n:(dest/n).read_bytes() for n in ('manifest.json','config.frozen.json','plan.jsonl')}
    runner = Runner(dest, provider_factory=factory)
    try:
        assert runner.step(max_requests=1)['generation'] == {'succeeded':1, 'pending':6}
        first = next(r for r in runner.store.rows('generation') if r['state']=='succeeded')
    finally:
        runner.close()
    runner = Runner(dest, provider_factory=factory)
    try:
        assert runner.step(concurrency=3)['generation'] == {'succeeded':7}
        assert backend.peak == 3
        assert set(backend.attempts.values()) == {1}
        assert runner.store.get(first['id']) == first
        assert all((dest/n).read_bytes()==v for n,v in frozen.items())
        assert not backend.batches
        assert runner.step(concurrency=10)['generation']=={'succeeded':7}
        assert sum(backend.attempts.values())==7
    finally:
        runner.close()


def test_parallel_request_limit_and_retry(tmp_path,data,monkeypatch):
    dest,b,f = setup_parallel(tmp_path,data,monkeypatch)
    r=Runner(dest,provider_factory=f)
    try:
        b.reject_once=r.ready('generation')[0]['id']
        r.step(max_requests=3,concurrency=10)
        assert sum(b.attempts.values())==3
        assert b.peak==3
        assert r.store.get(b.reject_once)['state']=='pending'
        assert r.step(concurrency=10)['generation']=={'succeeded':7}
        assert b.attempts[b.reject_once]==2
        assert sum(b.attempts.values())==8
    finally:r.close()


def test_parallel_stop_drains_existing_calls(tmp_path,data,monkeypatch):
    dest,b,f=setup_parallel(tmp_path,data,monkeypatch)
    r=Runner(dest,provider_factory=f)
    old=signal.getsignal(signal.SIGINT)
    try:
        b.stop_after=2
        with pytest.raises(KeyboardInterrupt):
            r.step(concurrency=2)
        assert r.status()['generation']=={'succeeded':2,'pending':5}
        assert sum(b.attempts.values())==2
        assert signal.getsignal(signal.SIGINT)==old
        b.stop_after=None
        assert r.step(concurrency=10)['generation']=={'succeeded':7}
        assert set(b.attempts.values())=={1}
    finally:r.close()


def test_parallel_budget_cap_drains_started_calls(tmp_path,data,monkeypatch):
    dest,b,f=setup_parallel(tmp_path,data,monkeypatch)
    r=Runner(dest,provider_factory=f)
    try:
        first=r.ready('generation')[0]
        reserve=r._reservation(first,r.request(first),'standard')[1]
        r.cfg['execution']['max_cost_usd']=reserve['total_usd']
        with pytest.raises(ValueError,match='max_cost_usd'):
            r.step(concurrency=10)
        assert r.status()['generation']=={'succeeded':1,'pending':6}
        assert sum(b.attempts.values())==1
    finally:r.close()


def test_batch_mode_ignores_concurrency(tmp_path,data,monkeypatch):
    dest,b,f=run_fixture(tmp_path,data,monkeypatch)
    r=Runner(dest,provider_factory=f)
    try:
        assert r.step(concurrency=10)['generation']=={'submitted':5,'pending':2}
        assert len(b.batches)==1
        assert b.calls==[('POST','/batches')]
    finally:r.close()


def test_concurrency_cli():
    assert parser().parse_args(['run','--study','test','--concurrency','10']).concurrency==10
    assert parser().parse_args(['judge','--study','test','--concurrency','10']).concurrency==10
    assert parser().parse_args(['run','--study','test']).concurrency==1


def test_ten_actual_concurrent_requests(tmp_path,data,monkeypatch):
    from heerbench.config import load_config
    from heerbench.planning import create_plan
    import yaml
    run_fixture(tmp_path,data,monkeypatch,kind='openai_compatible')
    cfgpath=tmp_path/'config.yaml'
    config=yaml.safe_load(cfgpath.read_text())
    config['repetitions']=3
    cfgpath.write_text(yaml.safe_dump(config))
    dest=tmp_path/'larger_run'
    create_plan(load_config(cfgpath),data,dest)
    plan=[json.loads(l) for l in (dest/'plan.jsonl').read_text().splitlines()]
    b=ConcurrentBackend(plan)
    b.barrier=threading.Barrier(10)
    r=Runner(dest,provider_factory=lambda cfg: FakeProvider(cfg,b))
    try:
        assert r.step(concurrency=10)['generation']=={'succeeded':21}
        assert b.peak==10
        assert set(b.attempts.values())=={1}
        assert r.store.db.execute("SELECT COUNT(*) FROM events WHERE event='standard_concurrency'").fetchone()[0]==1
    finally:r.close()
