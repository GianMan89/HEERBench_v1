# Reference construction and judge validation

## Scoring contract

A separate model grades one candidate answer against the question's required atomic criteria and applicable error checks. The judge receives the exact question, candidate text, reference answer, permitted alternatives, source excerpts and the complete model-visible scenario. The target model never receives its current answer key. Target identity, repetition and E1/E2/E3 condition are absent from judge metadata.

MA-derived tasks use `criterion_based_exemplar`: wording may differ and a source-supported alternative is accepted when it meets the stated requirements. C11 tasks use `authoritative_solution`: the Taktikzentrum solution governs the exercise answer. Equivalent English expressions and explicitly permitted variants are accepted; another tactical solution is not substituted. Evaluator-only original/translated solution passages are labelled separately from model-visible sources. Source-fidelity findings about invented scenario facts must be supported by model-visible material, rather than facts available only in a withheld solution.

Positive criteria receive `satisfied`, `not_satisfied` or `unscorable`. Error checks receive `error_present`, `error_absent` or `unscorable`. Omission of required content fails the corresponding positive criterion; omission of a warning is not automatically an assertion of its opposite. Unscorable denotes an unresolved reference or semantic ambiguity. It is neither a success nor a content zero.

The software verifies strict JSON, IDs, exact coverage and quotation/source references. It computes scores from the verified verdicts. Literal quotations establish an observable basis for review; they do not prove that the judge's interpretation is correct.

## Reference quotations and retries

An `answer_text` finding must contain an exact, nonempty substring of the decoded candidate answer. Short relevant quotations are preferable to paraphrased or reconstructed sentences. An omission finding has no invented quotation. The runtime retains complete raw responses before validation.

A malformed judge response can be retried using the identical frozen request. There are **at most three total automatic attempts, including the first**; transport attempts also consume this cap. The first protocol-valid response is accepted regardless of verdict. Valid unscorable or adverse ratings are not rerolled. All returned invalid attempts, errors, token usage and costs remain in `judge_attempt_history`. Retry attempts do not increase the number of target repetitions or independent judge observations. Report invalid-attempt incidence and final unresolved failures separately.

## Primary and secondary judges

The primary profile is `gpt6_luna_judge` (GPT-6 Luna); the secondary is `claude_haiku55_judge` (Claude Haiku 5.5). Both use high effort. These profiles are separate from the medium-effort target profiles, so changing judge settings does not change the target experiment. One primary judgment is planned for every successfully generated answer. The secondary profile scores a preselected 20% sample within each target model and repetition. Selection is independent of primary score. Rounding and generation failures affect the realised fraction. Secondary scores support sensitivity analysis and do not replace adverse primary results or form a majority vote. Both judges also occur as target-model families; report that overlap and examine potential family-related scoring differences.

The complete model-visible documents are placed in a stable `complete_scenario_documents` prefix keyed by document ID. Question-specific source identifiers, reference excerpts, rubric, candidate answer and response schema follow it. The full scoring contract remains stored for source and quotation validation. OpenAI caches the prefix for 30 minutes; Anthropic uses a one-hour breakpoint. Native batch requests use the same layout. Scenario grouping does not guarantee cache hits, and forecasts assume misses. Inspect returned `usage.cached_input_tokens` and cache-write fields in `judgements.jsonl` for measured behaviour.

The effective output cap remains `min(provider_limit, max(4096, 256 * verdict_count + 512))`. Reasoning consumes this budget. Inspect pilot truncation and protocol failures before freezing a main study; a larger budget, if needed, is a declared judge-setting revision.

## Single-expert preparation

The default panel contains 60 distinct real pilot answers: 10 development and 50 held out. Whole connected graph components remain on one side of the split. The held-out selector seeks coverage of scenario × ABF stage where feasible and exports achieved/missing strata. Ten development answers cannot cover all eleven scenarios. Component separation does not make shared scenario passages independent.

One military expert completes all criterion/error labels before seeing automated verdicts. Report the expert's involvement in corpus construction. AI-assisted draft labels reviewed by that expert must be described as assisted and adjudicated; do not call them independent unaided annotations. The design measures agreement with this single-expert reference and provides no inter-human agreement estimate.

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-prepare --study pilot_v101 --out reviews/judge_v101
```

The run-specific README explains `reviewer_1.csv` and `answers_blinded.md`. Keep `selection.private.json` and model-identity assignment files out of the blinded review. All CSV rows need a verdict. Never fill missing human decisions from the automated judge.

## Development and held-out comparison

After expert annotation:

```powershell
.\.venv\Scripts\python.exe -m heerbench judge-prepare reviews/judge_v101/pooled_run --selection reviews/judge_v101/selection.private.json --repetitions 1
.\.venv\Scripts\python.exe -m heerbench judge-prepare reviews/judge_v101/pooled_run --selection reviews/judge_v101/selection.private.json --repetitions 1 --judge-role secondary
.\.venv\Scripts\python.exe -m heerbench judge reviews/judge_v101/pooled_run
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v101/pooled_run --panel reviews/judge_v101 --split development
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v101/pooled_run --panel reviews/judge_v101 --split development --judge-role secondary
```

Both judges assess the same 60 fixed answers, producing 120 initial calibration requests. Human annotation is performed once. The primary role is the CLI default; `--judge-role secondary` requires `--selection` during preparation. Repeating preparation adds no duplicate requests. New pilot answers must be labelled anew; an earlier verdict cannot be copied merely because the question ID matches.

Inspect only development agreement when selecting or revising the judge. If a revision is needed, a `fork-judge` run retains the fixed target answers, original expert labels and partition while collecting new judge results under a new frozen prompt. This is an explicit judge-development operation; it does not produce additional target-model observations. Keep each candidate's reports separately. A revised prompt must also be used when creating the main study.

After choosing the judge:

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v101/pooled_run --panel reviews/judge_v101 --split heldout
.\.venv\Scripts\python.exe -m heerbench calibration-report reviews/judge_v101/pooled_run --panel reviews/judge_v101 --split heldout --judge-role secondary
```

The primary reports keep the names `judge_development_report.json` and `judge_heldout_report.json`. Secondary reports are `judge_secondary_development_report.json` and `judge_secondary_heldout_report.json`. Their labels and configuration hashes remain separate. Secondary reporting never overwrites primary reports or approval hashes. Review both judges before the main experiment; the existing software approval gate remains tied to the primary held-out report, while the secondary remains a sensitivity assessment.

The report includes criterion/error coverage, exact agreement, Cohen's kappa where defined, and failed-criterion/error-detection precision, recall and F1. Report sparse categories and unscorable cases. Many labels within one answer are dependent observations. One accepted judgment per answer does not measure judge repeatability.

A sample size or one agreement percentage cannot establish universal judge suitability. If held-out results motivate further tuning, collect a new held-out assessment before making a held-out validation claim.

## Acceptance and full scoring

The generated `judge_approval.template.json` contains the frozen judge/corpus fingerprint. After actual review, copy it to `judge_approval.json`, record the reviewer, UTC date, scope, rationale and limitations, and set `decision` to `approved` only if that is the expert's decision. Copy the report digest from `judge_approval.hashes.json`. No acceptance is supplied with the repository.

```powershell
.\.venv\Scripts\python.exe -m heerbench judge --study conference_v101 --approval reviews/judge_v101/judge_approval.json --heldout-report reviews/judge_v101/judge_heldout_report.json
.\.venv\Scripts\python.exe -m heerbench report --study conference_v101 --out reports/conference_v101 --plots
```

Use `--models MODEL_ID` to score a completed model independently. Full scoring checks that approval matches the actual judge, corpus and held-out report. Generation and calibration calls do not require that acceptance. The two-expert mode is available for a separately designed validation study, but it is not claimed by the default workflow.

## Inspecting failures

In PowerShell, substitute the actual segment path:

```powershell
Get-Content reviews/judge_v101/pooled_run/judgements.jsonl |
    ForEach-Object { $_ | ConvertFrom-Json } |
    Where-Object { $_.judge_status -eq "failed" } |
    Select-Object request_id, error |
    ConvertTo-Json -Depth 10
```

A quota/authentication error needs its provider cause resolved. A protocol error identifies malformed output. A valid unscorable rating requires substantive review. Do not delete completed answers or overwrite verdicts. Explicit transport recovery requires an exact request ID and reason, preserves the history and cannot bypass the three-attempt judge cap.
