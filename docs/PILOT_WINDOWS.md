# Windows workflow from installation to final reports

Open PowerShell in the `HEERBench` directory extracted into a new project folder. The commands below use the virtual-environment executable directly, so PowerShell activation policy does not affect them. Existing experiment folders remain untouched.

If you have already completed the v1.0.1 pilot and expert worksheet, **do not rerun them**. Apply the replacement-file patch in your existing repository and follow [JUDGE_RESTART.md](JUDGE_RESTART.md) to fork only the calibration. For a fresh installation, use the steps below. Maintenance changes no longer block resumption based on the code hash. Keep scientific settings and the original run records unchanged.

## 1. Install and validate

```powershell
py -3.13 -m venv .venv
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m pip install -c constraints.txt -e ".[test,plots]"
.\.venv\Scripts\python.exe -m heerbench validate
```

The first command creates an isolated Python environment. Installation adds the runner and its dependencies. Runtime validation checks questions, scoring records, source locators and graph closure. The deeper construction/provenance audit is optional (`.\.venv\Scripts\python.exe data/heerbench_v1/scripts/validate_dataset.py`). Neither requires maintaining repository-wide checksum lists. An optional full offline software check is `python -m pytest -q` using the same virtual-environment executable.

## 2. Enter keys

Put the raw keys into `secrets/openrouter.key`, `secrets/openai.key`, `secrets/anthropic.key` and `secrets/google.key`. Use one line without quotes or an assignment. The target pilot uses OpenRouter. The primary calibration judge needs GPT-6 Luna through OpenAI. Anthropic is needed only for Claude targets or explicitly enabled secondary judging. Google is needed only for Gemini targets. Empty unused key files are acceptable until those profiles are selected.

## 3. Review C11

Inspect `data/heerbench_v1/provenance/c11/README.md` and the supplied C11 question/ground-truth tables. The original solution is authoritative. Verify the English formulation and its decomposition, rather than replacing the original military solution. If a correction is needed, make and version it before freezing the main experiment. The automated checks do not establish translation accuracy.

## 4. Plan the pilot and inspect cost/capacity

```powershell
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot_v103 --repetitions 1 --plan-only
.\.venv\Scripts\python.exe -m heerbench preflight --study pilot_v103 --credentials
.\.venv\Scripts\python.exe -m heerbench estimate --study pilot_v103
```

These commands do not call model APIs. Check for a ready preflight and inspect both generation and judge forecasts. The forecast is the cost of the full plan, not remaining expenditure. It includes judging every pilot answer, while the calibration below judges only the selected 60 with the primary judge. Its optional forecast is not added to the full scoring total. Cache forecasts assume misses, so observed charges may be lower. Offline credential checks cannot prove account credits, permissions or live endpoint availability.

## 5. Run the fresh pilot

```powershell
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot_v103 --repetitions 1
.\.venv\Scripts\python.exe -m heerbench status --study pilot_v103
```

The frozen pilot covers all eleven scenarios, two chains per scenario, two target models and one repetition. It makes 388 target-generation requests. Only the run command makes paid generation calls. Repeating the identical command resumes unfinished requests. It does not generate another repetition or overwrite completed responses.

To test only a few dispatches first, append `--max-requests 5`, then resume without that option. Models can also be selected independently with `--models qwen35_9b` or `--models gemma4_31b`.

## 6. Prepare and complete the expert worksheet

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-prepare --study pilot_v103 --out reviews/judge_v103
```

Open `reviews/judge_v103/answers_blinded.md` and `reviews/judge_v103/reviewer_1.csv`. Complete every criterion-level verdict using the supplied question, candidate answer, reference, criteria and sources. Preserve IDs and CSV columns. A positive criterion uses `satisfied`, `not_satisfied` or `unscorable`; an error check uses `error_present`, `error_absent` or `unscorable`. Use unscorable for an ambiguous assessment basis, not for an omitted candidate statement.

There are 60 selected answers, not 60 CSV rows. Each answer has multiple criteria and error checks. Complete this worksheet once for the primary judge. These are newly generated answers, so old verdicts must not be copied by question ID. Do not inspect automated labels first. If AI assists draft annotation, record that assistance and your final checking accurately. No second human reviewer is claimed.

## 7. Run the primary calibration judge

```powershell
.\.venv\Scripts\python.exe -m heerbench judge-prepare reviews/judge_v103/pooled_run --selection reviews/judge_v103/selection.private.json --repetitions 1
.\.venv\Scripts\python.exe -m heerbench judge reviews/judge_v103/pooled_run
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v103/pooled_run --panel reviews/judge_v103 --split development
```

This prepares 60 primary requests. Repeating preparation does not duplicate them. Batch submission is asynchronous; repeat the judge command after jobs finish until the status is terminal, then inspect development agreement. Invalid judge responses receive at most three total automatic attempts; a valid adverse or unscorable verdict is not retried. Check `judgements.jsonl` for unresolved technical failures and output truncation. Its usage fields record actual cached input and cache writes. Do not count judge failures as incorrect target answers.

If the judge needs revision, follow the fixed-answer judge-development workflow in `docs/judging.md`. A prompt revised after examining held-out agreement needs a fresh held-out evaluation.

## 8. Inspect held-out agreement and record the actual decision

After the judge is chosen and frozen:

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v103/pooled_run --panel reviews/judge_v103 --split heldout
```

Read `judge_heldout_report.json`, including coverage and failed-criterion/error-detection results. If you accept the primary judge for the stated scope, copy `judge_approval.template.json` to `judge_approval.json`. Set `decision` to `approved`; enter your actual name, UTC date, scope, rationale and limitations. Copy `heldout_report_sha256` from `judge_approval.hashes.json`. Preserve `configuration_sha256` and the human review metadata. Secondary judging is disabled by default. The software does not invent acceptance or apply a universal scientific cutoff.

## 9. Plan main experiments

To plan the default pool, all scenarios and three repetitions:

```powershell
.\.venv\Scripts\python.exe -m heerbench run --study conference_v103 --group default --repetitions 3 --plan-only
.\.venv\Scripts\python.exe -m heerbench preflight --study conference_v103 --credentials
.\.venv\Scripts\python.exe -m heerbench estimate --study conference_v103
```

Use `--models MODEL_ID` instead of `--group default` for a smaller initial plan. Use `--group frontier` for the optional frontier pool. The catalogue contains 25 distinct targets across the two pools; overlapping Gemma is not run twice under the same model/repetition ID. A model present in the catalogue is not automatically selected.

## 10. Execute chosen main targets

```powershell
.\.venv\Scripts\python.exe -m heerbench run --study conference_v103 --models qwen35_9b --repetitions 3
.\.venv\Scripts\python.exe -m heerbench status --study conference_v103
```

Run another model later by replacing its ID. To execute the complete selected pool use `--group default` or `--group frontier`. Native batch jobs are asynchronous. Repeat the same command after submitted jobs finish to collect them and advance dependent waves. Successful requests remain unchanged. Incremental model selection and total repetition semantics are documented in `docs/incremental_reporting.md`.

## 11. Score completed models and generate reports

```powershell
.\.venv\Scripts\python.exe -m heerbench judge --study conference_v103 --models qwen35_9b --approval reviews/judge_v103/judge_approval.json --heldout-report reviews/judge_v103/judge_heldout_report.json
.\.venv\Scripts\python.exe -m heerbench report --study conference_v103 --out reports/conference_v103 --plots
```

Omit `--models` to score all completed segments. A group must finish generation before its judge requests are prepared. Repeat judge calls when batch jobs remain pending. Reporting can be repeated after new models finish; original runs remain immutable. Publish the planned model panel, actual coverage, paired contrasts, source-subset results, calibration limitations and any unresolved failures.
