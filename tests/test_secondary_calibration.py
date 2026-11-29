"""Both frozen judge profiles share one synthetic expert panel without mixing results."""
import json

import pytest

from heerbench.cli import parser
from heerbench.evaluation import calibration_report, prepare_judges
from heerbench.judge_validation import judge_configuration_digest, validate_judge_approval
from heerbench.util import canonical, digest

from test_single_expert_calibration import (
    runner, panel, fill_test_labels, complete_test_judges,
)


def prepare_both(runner, directory):
    return [prepare_judges(runner, validation_selection=directory / "selection.private.json",
                           judge_role=role) for role in ("primary", "secondary")]


def test_cli_selects_one_configured_calibration_role():
    cli = parser()
    for command, options in [
        ("judge-prepare", ["--selection", "selection.private.json"]),
        ("calibration-report", ["--panel", "panel"]),
    ]:
        assert cli.parse_args([command, "run", *options]).judge_role == "primary"
        assert cli.parse_args([command, "run", *options, "--judge-role", "secondary"]).judge_role == "secondary"
        with pytest.raises(SystemExit):
            cli.parse_args([command, "run", *options, "--judge-role", "unknown"])


def test_both_judges_use_identical_panel_and_do_not_duplicate_requests(runner):
    directory, selection = panel(runner)
    frozen_panel = (directory / "selection.private.json").read_bytes()
    template = (directory / "judge_approval.template.json").read_bytes()
    queued = prepare_both(runner, directory)
    assert [result["new_judge_requests"] for result in queued] == [8, 8]
    assert all(result["new_judge_requests"] == 0 for result in prepare_both(runner, directory))
    expected = {row["task_id"] for row in selection["assignment"]}
    for profile in ("test-primary", "test-secondary"):
        rows = [row for row in runner.store.rows("judge") if row["plan"]["executor_id"] == profile]
        assert {row["plan"]["generation_request_id"] for row in rows} == expected
        assert {row["plan"]["judge_role"] for row in rows} == {"calibration"}
    assert (directory / "selection.private.json").read_bytes() == frozen_panel
    assert (directory / "judge_approval.template.json").read_bytes() == template


def test_secondary_reports_keep_predictions_separate_and_preserve_primary_approval_files(runner):
    directory, selection = panel(runner)
    prepare_both(runner, directory)
    fill_test_labels(directory, selection)
    complete_test_judges(runner)
    for row in runner.store.rows("judge"):
        if row["plan"]["executor_id"] != "test-secondary":
            continue
        result = row["result"]
        for criterion in result["judgement"]["criterion_results"]:
            criterion.update(verdict="not_satisfied", basis="omission", answer_evidence_ids=[],
                             rationale="Synthetic secondary disagreement for integration testing.")
        runner.store.update(row["id"], "succeeded", result=result)
    primary = calibration_report(runner, directory)
    preserved = {p.name: p.read_bytes() for p in directory.glob("*.json")}
    secondary = calibration_report(runner, directory, judge_role="secondary")
    assert primary["heldout"]["by_kind"]["positive"]["agreement"] == 1
    assert secondary["heldout"]["by_kind"]["positive"]["agreement"] == 0
    assert primary["heldout"]["panel_sha256"] == secondary["heldout"]["panel_sha256"]
    assert primary["heldout"]["reference_labels_sha256"] == secondary["heldout"]["reference_labels_sha256"]
    assert secondary["heldout"]["judge_configuration_sha256"] == judge_configuration_digest(
        runner.cfg["judge_system"], runner.cfg["judge_models"][1], runner.dataset.fingerprint)
    for filename, contents in preserved.items():
        assert (directory / filename).read_bytes() == contents
    assert (directory / "judge_secondary_development_report.json").exists()
    assert (directory / "judge_secondary_heldout_report.json").exists()
    assert (directory / "calibration_secondary_report.json").exists()
    assert not (directory / "judge_secondary_approval.hashes.json").exists()
    approval = json.loads((directory / "judge_approval.template.json").read_text())
    approval.update(decision="approved", approved_by="SYNTHETIC UNIT TEST ONLY",
                    approved_at_utc="2000-01-01T00:00:00Z", scope="UNIT TEST ONLY",
                    decision_rationale="Exercise binding, not scientific acceptance.",
                    heldout_report_sha256=digest(secondary["heldout"]))
    with pytest.raises(ValueError, match="configuration"):
        validate_judge_approval(approval, system_prompt=runner.cfg["judge_system"],
            judge_config=runner.cfg["judge_models"][0], corpus_digest=runner.dataset.fingerprint,
            heldout_report=secondary["heldout"])


def test_secondary_only_report_does_not_create_primary_approval_hashes(runner):
    directory, selection = panel(runner)
    prepare_judges(runner, validation_selection=directory / "selection.private.json", judge_role="secondary")
    assert json.loads((runner.root / "judge_sample.json").read_text())["primary_answer_count"] == 0
    fill_test_labels(directory, selection, splits=("development",))
    complete_test_judges(runner)
    report = calibration_report(runner, directory, split="development", judge_role="secondary")
    assert report["development"]["n_answers"] == 2
    assert (directory / "calibration_secondary_development_report.json").exists()
    assert not (directory / "judge_approval.hashes.json").exists()
    assert not (directory / "judge_development_report.json").exists()


def test_secondary_selection_cannot_bypass_main_sample_or_approval(runner):
    with pytest.raises(ValueError, match="requires --selection"):
        prepare_judges(runner, judge_role="secondary")
    assert runner.store.rows("judge") == []
    directory, _ = panel(runner)
    for operation in (
        lambda: prepare_judges(runner, validation_selection=directory / "selection.private.json", judge_role="unknown"),
        lambda: calibration_report(runner, directory, judge_role="unknown"),
    ):
        with pytest.raises(ValueError, match="primary or secondary"):
            operation()


@pytest.mark.parametrize("corruption", ["unknown_executor", "changed_secondary_config", "wrong_submitted_model"])
def test_primary_report_still_rejects_unknown_or_tampered_secondary_records(runner, corruption):
    directory, selection = panel(runner)
    prepare_both(runner, directory)
    fill_test_labels(directory, selection)
    complete_test_judges(runner)
    row = next(row for row in runner.store.rows("judge") if row["plan"]["executor_id"] == "test-secondary")
    if corruption == "unknown_executor":
        row["plan"]["executor_id"] = "unconfigured-third-judge"
        runner.store.db.execute("UPDATE tasks SET plan=? WHERE id=?", (canonical(row["plan"]), row["id"]))
        runner.store.db.commit()
    elif corruption == "changed_secondary_config":
        runner.cfg["judge_models"][1]["model"] = "different-secondary-version"
    else:
        request = runner.store.unpack_request(row["request"])
        request["model"] = "different-submitted-version"
        runner.store.update(row["id"], "succeeded", request=runner.store.pack_request(request))
    with pytest.raises(ValueError, match="configuration"):
        calibration_report(runner, directory)
    assert not (directory / "judge_approval.hashes.json").exists()
