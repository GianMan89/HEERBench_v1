"""Regression checks for the native-Windows failures seen in the first pilot.

The Windows lock API is simulated when this suite runs on POSIX. This is not
a claim that a native Windows installation was exercised by this test run.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from heerbench import locking
from heerbench.locking import exclusive_file_lock
from heerbench.store import Store
from heerbench.studies import study_lock, study_segments
from heerbench.study_calibration import prepare_study_calibration
from heerbench.util import atomic_text, verified_blob_bytes, write_json


def test_windows_lock_is_nonblocking_rewinds_and_releases_on_exception(tmp_path, monkeypatch):
    calls = []
    held = False

    def lock(fd, mode, length):
        nonlocal held
        calls.append((mode, length, os.lseek(fd, 0, os.SEEK_CUR)))
        if mode == 1:
            if held:
                raise OSError(13, "sharing violation")
            held = True
        else:
            held = False

    # Replace this module's os binding, not the global platform name used by pathlib.
    monkeypatch.setattr(locking, "os", SimpleNamespace(name="nt"))
    monkeypatch.setitem(sys.modules, "msvcrt", SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2, locking=lock))
    path = tmp_path / "existing_empty.lock"
    path.touch()
    with pytest.raises(RuntimeError, match="deliberate body failure"):
        with exclusive_file_lock(path, "busy"):
            with pytest.raises(ValueError, match="busy"):
                with exclusive_file_lock(path, "busy", error_type=ValueError):
                    pytest.fail("A competing lock entered its protected section")
            raise RuntimeError("deliberate body failure")
    assert held is False
    assert calls == [(1, 1, 0), (1, 1, 0), (2, 1, 0)]
    with exclusive_file_lock(path, "busy"):
        assert held
    assert not held and path.exists()


def test_study_and_run_locks_protect_against_a_second_owner(tmp_path):
    root = tmp_path / "run"
    store = Store(root)
    try:
        with store.lock():
            with pytest.raises(RuntimeError, match="Another orchestrator"):
                with store.lock():
                    pytest.fail("Concurrent run owner acquired lock")
        with study_lock(root):
            with pytest.raises(ValueError, match="Another process"):
                with study_lock(root):
                    pytest.fail("Concurrent study owner acquired lock")
        with store.lock():
            pass
    finally:
        store.close()


@pytest.mark.parametrize("text", ["line one\nline two\n", "Größe – météo\n", "mixed\r\nline\n"])
def test_canonical_writes_and_platform_crlf_recovery_preserve_exact_text(tmp_path, text):
    path = tmp_path / "artifact.txt"
    atomic_text(path, text)
    expected = text.encode("utf-8")
    key = hashlib.sha256(expected).hexdigest()
    assert path.read_bytes() == expected
    assert verified_blob_bytes(path, key) == expected
    translated = expected.replace(b"\n", b"\r\n")
    path.write_bytes(translated)
    assert verified_blob_bytes(path, key) == expected
    assert path.read_bytes() == translated  # Integrity recovery never mutates a stored artifact.


def test_newline_recovery_does_not_accept_corruption_or_invalid_ids(tmp_path):
    path = tmp_path / "artifact.txt"
    path.write_bytes(b"changed\r\n")
    key = hashlib.sha256(b"original\n").hexdigest()
    with pytest.raises(ValueError, match="Artifact hash mismatch"):
        verified_blob_bytes(path, key)
    with pytest.raises(ValueError, match="Invalid content-addressed"):
        verified_blob_bytes(path, "../../outside")


def test_store_checks_translated_blobs_and_rejects_symlink_escape(tmp_path):
    store = Store(tmp_path / "run")
    try:
        original = "Météo\nline two\n"
        key = store.put_blob(original)
        blob = store.root / "blobs" / key[:2] / (key + ".txt")
        blob.write_bytes(original.encode("utf-8").replace(b"\n", b"\r\n"))
        assert store.get_blob(key) == original
        outside = tmp_path / "outside.txt"
        outside.write_bytes(original.encode("utf-8"))
        blob.unlink()
        try:
            blob.symlink_to(outside)
        except OSError:
            pytest.skip("This test account cannot create symlinks")
        with pytest.raises(ValueError, match="outside its run"):
            store.get_blob(key)
    finally:
        store.close()


def test_calibration_pool_reads_crlf_without_changing_the_old_run(tmp_path, monkeypatch):
    from test_study_calibration import _segment, _file_snapshot

    source = _segment(tmp_path / "source")
    store = Store(source)
    try:
        record = store.rows("generation")[0]
        original = "Original scenario text\nMétéo\n"
        blob_id = store.put_blob(original)
        request = dict(record["request"], prefix_blob=blob_id)
        store.update(record["id"], record["state"], request=request)
        blob = source / "blobs" / blob_id[:2] / (blob_id + ".txt")
        blob.write_bytes(original.encode("utf-8").replace(b"\n", b"\r\n"))
    finally:
        store.close()
    before = _file_snapshot(source)
    out = tmp_path / "pooled"
    out.mkdir()
    real_replace = os.replace

    def windows_directory_replace(src, dst):
        if Path(src).is_dir() and Path(dst).exists():
            raise PermissionError("Windows cannot replace the existing destination directory")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", windows_directory_replace)
    result = prepare_study_calibration([source], out)
    assert result["manifest"]["new_target_generation_requests"] == 0
    assert _file_snapshot(source) == before
    copied = out / "blobs" / blob_id[:2] / (blob_id + ".txt")
    assert copied.read_bytes() == original.encode("utf-8")
    assert hashlib.sha256(copied.read_bytes()).hexdigest() == blob_id


def test_historical_study_discovery_is_read_only_but_execution_stays_frozen(tmp_path):
    from test_study_calibration import _segment
    from heerbench.runner import load_run
    import json

    study = tmp_path / "runs" / "UNIT_TEST_PILOT_STUDY"
    source = _segment(study / "segments" / "first")
    write_json(study / "study.json", {"study_id": study.name})
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["software_sha256"] = "older-code-revision"
    write_json(manifest_path, manifest)
    before = manifest_path.read_bytes()
    assert study_segments(study.parent, study.name) == [str(source)]
    assert manifest_path.read_bytes() == before
    with pytest.raises(ValueError, match="code changed"):
        load_run(source)


def test_request_progress_preserves_stdout_and_keeps_content_private(tmp_path, monkeypatch, capsys):
    from test_studies import config, no_network
    import httpx
    from heerbench.dataset import Dataset
    from heerbench.providers.base import GenerationResponse, TokenUsage
    from heerbench.runner import Runner
    from heerbench.studies import prepare_study
    from heerbench.util import project_root

    monkeypatch.setattr(httpx.Client, "request", no_network)
    monkeypatch.setattr("heerbench.credentials.read_api_key", no_network)
    monkeypatch.setattr("heerbench.runner.validate_credentials", lambda model: None)
    monkeypatch.delenv("HEERBENCH_PROGRESS", raising=False)
    data = Dataset(project_root() / "data/heerbench_v1")
    cfg = config(tmp_path, data, models=("A", "B"), mode="pilot")
    cfg["generator_system"] = Path(cfg["prompt_file"]).read_text(encoding="utf-8") + "\nPRIVATE_PROMPT_CONTENT_SENTINEL"
    selection = prepare_study(cfg, tmp_path / "runs", "progress_fixture")

    class OfflineProvider:
        def generate(self, request):
            return GenerationResponse(request.request_id, "PRIVATE_ANSWER_CONTENT_SENTINEL",
                                      request.model, request.model, "UNIT_TEST_FIXTURE_ONLY", "stop",
                                      TokenUsage(input_tokens=1, output_tokens=1), {}, 0.0, "fixture-hash")

        def close(self):
            pass

    runner = Runner(selection["new_segment"], provider_factory=lambda model: OfflineProvider())
    try:
        runner.step(max_requests=1, model_ids=["A"], repetitions={"A": [1]})
        out = capsys.readouterr()
        assert out.out == ""
        assert "generation 0/7 complete" in out.err
        assert "generation 1/7 complete" in out.err
        assert "request started | A " in out.err and "request succeeded | A " in out.err
        assert "PRIVATE_PROMPT_CONTENT_SENTINEL" not in out.err
        assert "PRIVATE_ANSWER_CONTENT_SENTINEL" not in out.err
        assert all(r["state"] == "pending" for r in runner.store.rows("generation")
                   if r["plan"]["model_id"] == "B")

        monkeypatch.setenv("HEERBENCH_PROGRESS", "0")
        runner.step(max_requests=1, model_ids=["A"], repetitions={"A": [1]})
        out = capsys.readouterr()
        assert out.out == "" and out.err == ""
    finally:
        runner.close()
