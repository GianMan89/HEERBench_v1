"""The published construction audit is standalone and preserves source bytes."""
import json
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/heerbench_v1"
SCRIPT = DATA / "scripts/validate_dataset.py"


def test_original_subset_hash_input_preserves_upstream_byte_spelling(tmp_path):
    namespace = runpy.run_path(str(SCRIPT))
    original = b'{ "case_id": "C1", "text": "quoted" }\r\n{"case_id":"C2"}\n'
    combined = tmp_path / "combined.jsonl"
    combined.write_bytes(original + b'{"case_id":"C11","text":"native addition"}\n')
    assert namespace["original_subset_bytes"](combined, {"C1", "C2"}) == original
    assert namespace["original_subset_bytes"](combined, {"C11"}) != original


def test_construction_validator_uses_standard_library_and_does_not_rewrite_release():
    manifest = DATA / "provenance/MA_Bench_MANIFEST.json"
    before = manifest.read_bytes()
    completed = subprocess.run([sys.executable, "-S", str(SCRIPT)], cwd=ROOT,
                               capture_output=True, text=True, encoding="utf-8", check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = json.loads(completed.stdout)
    assert result["valid"] and result["errors"] == []
    assert result["source_packets_checked"] == 11
    assert result["model_visible_documents"] == 116
    assert result["evaluator_only_documents"] == 34
    assert result["source_groups"]["ma_bench"]["questions"] == 488
    assert result["source_groups"]["deu_htw9293"]["questions"] == 34
    assert manifest.read_bytes() == before
