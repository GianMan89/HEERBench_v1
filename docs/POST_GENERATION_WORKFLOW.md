# HEERBench: finish scoring and validate the judges

This workflow continues `conference_v103_r1` after target generation. It uses saved answers. The original Luna/medium evaluation remains the baseline. Additional judges and human references are stored under `judge_extras/`; reports are stored under `reports/`.

The package supplies additional research scripts, the exact earlier transport patch in `transport_patch/`, and a two-arm C11 importer. It adds no dependencies, test suite, CI workflow, or fingerprint system. Do not copy synthetic smoke data into a research run.

## Recommended scope

| Evaluation | Luna/medium | Opus 5/high | GPT-6 Astra/high |
| --- | --- | --- | --- |
| All retained main-study answers | Finish original judging | — | — |
| Matched general sample, 77 answers/model | Reuse | Judge | Only overlapping C11/human items by default |
| All C11 answers, normally 74/model | Reuse | Judge | Judge |
| Fresh human core, 66 answers total | Reuse | Judge | Judge |
| Historical calibration, 60 answers | Existing results; optional separate replay | Compare | Compare |
| Colleague: DeepSeek/high, no UMT and UMT | Judge imported answers | Judge imported answers | Judge imported answers |
| Fixed repeat audit, 22 answers | Separate repeat | Separate repeat | Separate repeat |

The broad sample chooses one A, one B and one F question in each of 11 scenarios. A contributes E1; B and F each contribute E1/E2/E3. The questions are matched across all target models; they are not necessarily a connected chain. This gives 77/model. Adding all C11 answers gives 77 + 74 - 7 = 144/model for Opus. Astra normally covers C11 plus the fresh human core. With M retained models, that is 218M additional calls before calibration, human-core additions, colleague outputs and repeats. Overlapping observations are deduplicated. A full three-judge comparison across the general sample is available by also giving Astra `--subset broad c11 human_core` from its first execution.

At 22 retained models, the main additional scope is 3,168 Opus and 1,628 Astra judgments. These are substantial high-reasoning runs: inspect estimates and observed pilot usage before bulk execution. The estimate is based on the local price catalogue and an assumed number of output tokens; it is not an invoice or spending cap.

Three judges here represent two provider families. Their votes are not independent, and a two-OpenAI/one-Anthropic majority is not a reference standard. The previously discussed third-family judge is an optional extension if access/quota is usable; it does not block this workflow.

## 0. Install the additional files

Stop running HEERBench processes. Extract this ZIP into the repository root:

```powershell
Set-Location "C:\Users\gianl\Documents\Code\HEERBench_v1"
$hb = ".\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
Expand-Archive -LiteralPath "$HOME\Downloads\HEERBench_post_generation_toolkit.zip" -DestinationPath . -Force
& $hb -m heerbench judge --help
```

If help already lists `--cancel-batches`, `--resume-only` and `--transport`, the transport patch is installed. Otherwise copy its four existing implementation files:

```powershell
Copy-Item .\transport_patch\src\heerbench\cli.py .\src\heerbench\cli.py -Force
Copy-Item .\transport_patch\src\heerbench\runner.py .\src\heerbench\runner.py -Force
Copy-Item .\transport_patch\src\heerbench\studies.py .\src\heerbench\studies.py -Force
Copy-Item .\transport_patch\src\heerbench\providers\openai.py .\src\heerbench\providers\openai.py -Force
& $hb -m heerbench judge --help
```

The transport copies are the earlier provided patch, not a replacement of the whole repository. Existing dataset, model catalogue, secrets and run journals stay in place.

## 1. Finish the original Luna baseline

Use the helper one step at a time:

```powershell
.\scripts\finish_luna.ps1 -Step status
.\scripts\finish_luna.ps1 -Step cancel
```

Repeat **cancel**, not just status, until old batches are collected. Cancellation can take up to ten minutes at OpenAI; partial completed results are collected first. There must be no unresolved `submitted`, `collecting`, `submitting` or `uncertain` batch. An unconfirmed submission requires its actual provider batch ID and the existing `adopt-batch` command; never reset its individual requests while its batch is unresolved.

Next:

```powershell
.\scripts\finish_luna.ps1 -Step prepare
.\scripts\finish_luna.ps1 -Step run -Concurrency 5 -MaxRequests 10
.\scripts\finish_luna.ps1 -Step run -Concurrency 10
.\scripts\finish_luna.ps1 -Step status
.\scripts\finish_luna.ps1 -Step failures
```

The helper discovers actual retained model IDs, excludes `muse_spark13`, `minimax_m3` and `gemini31_pro`, reuses an accepted Luna approval/report already stored in a completed segment, and prepares every missing primary judge task, including GLM and Mistral. It does not assume the final model count.

The native commands behind the operational steps are:

```powershell
& $hb -m heerbench judge --study conference_v103_r1 --cancel-batches
# Once all batches are collected, prepare all retained models using your actual accepted files:
# & $hb -m heerbench judge-prepare --study conference_v103_r1 --models $Models --approval $approval --heldout-report $heldout
# The helper resolves those variables from existing segments.
& $hb -m heerbench judge --study conference_v103_r1 --resume-only --transport standard --concurrency 10
```

Prefer the helper for the last command if excluded model segments still exist in the active study; it supplies the retained-model list explicitly. `--resume-only` does not prepare new tasks. Always complete the separate prepare step. `--max-requests 0` is not supported.

For an inspected transport failure with no stored result and fewer than three attempts:

```powershell
& $hb -m heerbench recover "$segment" --request-id "$requestId" --reason "Transport recovery after all old batches were collected"
.\scripts\finish_luna.ps1 -Step run -Concurrency 10
```

Use real segment/request IDs from `-Step failures`. Fix an unsupported parameter, credentials problem or persistent quota problem before retrying. An uncertain retry may duplicate a provider charge. Do not reset attempts. A cancelled request already at three attempts, an unscorable verdict, or a record with any stored judge result remains outside this recovery route. Report residual missing coverage explicitly; the new judges can still assess the target answer independently.

The baseline is operationally finished when no retained generation/judge task is pending/running/submitted/uncertain, every successful generation has a primary judge task, and all batches are resolved. A progress display at 100% can include failures and unscorable cases. Scorable coverage is a separate number.

```powershell
.\scripts\finish_luna.ps1 -Step report
```

This writes `reports/conference_v103_r1_luna_baseline`. The original study remains the source of its results.

## 2. Resolve the original calibration files and freeze additional profiles

Keep these PowerShell variables for later steps:

```powershell
$hb = ".\.venv\Scripts\python.exe"
$Study = "conference_v103_r1"
$X = "judge_extras"
New-Item -ItemType Directory -Force $X | Out-Null
$s = (& $hb -m heerbench status --study $Study | ConvertFrom-Json)
$sourceSegment = ($s.segments | Where-Object {
    Test-Path -LiteralPath (Join-Path $_.segment "judge_approval.json")
} | Select-Object -First 1).segment
if (-not $sourceSegment) { throw "No previously judged source segment found." }

# Point these two variables to your ORIGINAL 60-answer selection and FINAL accepted labels.
# These example locations must be adjusted if your files are elsewhere.
$oldSelection = ".\reviews\judge_v103\selection.private.json"
$oldLabels = ".\reviews\judge_v103\reviewer_1.csv"
Get-ChildItem .\reviews -Recurse -Filter selection.private.json | Select-Object FullName

& $hb scripts/heerbench_extra_judges.py configure --luna-source "$sourceSegment" --out "$X/judges.json"
```

Use the final accepted reviewer file, including the earlier correction; do not substitute an earlier 465-label version. The intended original panel has 60 answers / 472 labels, with 10 development and 50 historical validation answers. The helper reports the actual imported counts.

Profiles are `claude_opus5_high`, `gpt6_astra_high` (32,768 output-token allowance), and `gpt6_luna_judge` copied from the frozen source (medium/16,384). Output limits include reasoning where the provider counts it. These budgets are for the new judge configuration only. Exact supported effort is `high`; do not silently switch settings partway through a run.

## 3. Check the new judges against the existing expert panel

```powershell
& $hb scripts/prepare_judge_history.py --selection "$oldSelection" --labels "$oldLabels" --source-segment "$sourceSegment" --out "$X/history"

# First, only the ten development answers.
foreach ($j in @("claude_opus5_high", "gpt6_astra_high")) {
    & $hb scripts/heerbench_extra_judges.py run --items "$X/history/items.jsonl" --config "$X/judges.json" --judge $j --subset development --concurrency 2 --out "$X/history_${j}_development"
    if ($LASTEXITCODE -ne 0) { throw "Historical development judging failed." }
}

& $hb scripts/heerbench_judge_analysis.py compare --items "$X/history/items.jsonl" --ratings "$X/history/expert_ratings.jsonl" "$X/history_claude_opus5_high_development/ratings.jsonl" "$X/history_gpt6_astra_high_development/ratings.jsonl" --subsets development --out reports/judge_history_development
```

Inspect evidence/JSON coverage and disagreements. Use the shared v103 rubric and prompt for the main cross-judge comparison. If a deliberate new wording revision is needed, save it as a different experiment; do not silently mix a prompt change with a model comparison. Freeze judge settings before opening the fresh human labels.

Then run the old 50-answer comparison:

```powershell
foreach ($j in @("claude_opus5_high", "gpt6_astra_high")) {
    & $hb scripts/heerbench_extra_judges.py run --items "$X/history/items.jsonl" --config "$X/judges.json" --judge $j --subset heldout --concurrency 2 --out "$X/history_${j}_heldout"
    if ($LASTEXITCODE -ne 0) { throw "Historical comparison failed." }
}
& $hb scripts/heerbench_judge_analysis.py compare --items "$X/history/items.jsonl" --ratings "$X/history/expert_ratings.jsonl" "$X/history_claude_opus5_high_heldout/ratings.jsonl" "$X/history_gpt6_astra_high_heldout/ratings.jsonl" --subsets heldout --out reports/judge_history_heldout
```

These 50 are historical validation data, not a fresh held-out sample: their results have already influenced the project. Keep the original Luna calibration report alongside this comparison. An optional separate Luna replay over these saved answers can be run with `gpt6_luna_judge`; label it as a replay, not the original result. The CSV comparison names reference/comparison directions explicitly; use the expert as reference for precision/recall. Failure F1 and kappa are symmetric for the same binary class.

## 4. Select the fresh human core, before seeing new machine verdicts

```powershell
& $hb scripts/heerbench_extra_judges.py export --study $Study --scope all --index-only --out "$X/frame"
& $hb scripts/heerbench_judge_analysis.py human-prepare --items "$X/frame/items.jsonl" --old-selection "$oldSelection" --exclude-reviewed-model-case gpt6_astra:C11 --core 66 --blind-prefix CORE --out "$X/human_core"
& $hb scripts/heerbench_judge_analysis.py repeat-select --items "$X/human_core/selected_items.jsonl" --n 22 --out "$X/repeat_sample"
```

This selects two fresh answers per scenario × A/B/F cell: 11 × 3 × 2 = 66 answers. It excludes prior calibration identities and the already inspected Astra/C11 set. Add other previously reviewed selections/model-case exclusions if appropriate. The selection is random within these strata, independent of judge scores. It reports achieved family/condition coverage rather than claiming forced family balance.

The two experts can start as soon as profiles and rubric are fixed. Give expert 1 **only** `judge_extras/human_core/reviewer_1/`, and expert 2 only `reviewer_2/`. Each folder contains a full `answers.html` evidence packet and a blank CSV. Both assess all 66 answers independently. Do not divide the sample into 33 answers per expert. Keep private mapping, judge scores and the other expert's CSV with the coordinator.

## 5. Prepare one deduplicated pool and run the extra judges

```powershell
& $hb scripts/heerbench_extra_judges.py export --study $Study --scope union --out "$X/audit"
& $hb scripts/heerbench_extra_judges.py merge --items "$X/audit/items.jsonl" "$X/human_core/selected_items.jsonl" --out "$X/pool"

& $hb scripts/heerbench_extra_judges.py estimate --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge claude_opus5_high --subset broad c11 human_core
& $hb scripts/heerbench_extra_judges.py estimate --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge gpt6_astra_high --subset c11 human_core

& $hb scripts/heerbench_extra_judges.py run --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge claude_opus5_high --subset broad c11 human_core --concurrency 3 --max-items 10 --out "$X/opus"
& $hb scripts/heerbench_extra_judges.py run --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge gpt6_astra_high --subset c11 human_core --concurrency 3 --max-items 10 --out "$X/astra"
```

Inspect each `summary.json` and the first returned judgments. Estimates use approximate input tokens, assumed output tokens, catalogue rates and no cache discount. Returned-attempt costs include invalid responses but are not provider invoices; uncertain calls can add unobserved cost. For bulk, remove only the item limit:

```powershell
& $hb scripts/heerbench_extra_judges.py run --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge claude_opus5_high --subset broad c11 human_core --concurrency 3 --out "$X/opus"
& $hb scripts/heerbench_extra_judges.py run --items "$X/pool/items.jsonl" --config "$X/judges.json" --judge gpt6_astra_high --subset c11 human_core --concurrency 3 --out "$X/astra"
```

Reusing the same command resumes unfinished work. Keep the same input/configuration/subset and output directory. Valid negative and unscorable verdicts are not retried for a different decision. Invalid protocol responses and explicitly retryable provider errors get at most three attempts. After diagnosing the cause, `--retry-failed` or `--retry-uncertain` can explicitly recover eligible new-study attempts below that cap. Uncertain recovery may duplicate charges. Ctrl+C stops new work and saves in-flight responses.

The baseline Luna labels are copied from the journal into `pool/baseline_ratings.jsonl`. They are not generated again. All baseline contracts are retained unchanged when available; judge identity and generator identity remain outside the grading input.

## 6. Compare judges and select C11 diagnostic reviews

```powershell
$ratings = @("$X/pool/baseline_ratings.jsonl", "$X/opus/ratings.jsonl", "$X/astra/ratings.jsonl")
& $hb scripts/heerbench_judge_analysis.py compare --items "$X/pool/items.jsonl" --ratings $ratings --subsets broad c11 human_core --out reports/judge_comparison

& $hb scripts/heerbench_judge_analysis.py human-prepare --items "$X/pool/items.jsonl" --old-selection "$oldSelection" "$X/human_core/selection.private.json" --ratings $ratings --core 0 --diagnostic 12 --blind-prefix DIAG --out "$X/human_diagnostic"
```

The diagnostic packet contains up to 12 actual C11 disagreements, kept separate from the random core. It may be smaller if fewer disagreements are available. The already noticed semantic-equivalence cases (for example B005, F002, F004 and F005) remain named case audits; do not claim that a targeted disagreement set estimates benchmark-wide error frequency.

Key reports:

| File | Interpretation |
| --- | --- |
| `coverage.csv` | Binary, unscorable and missing criterion decisions |
| `pairwise_agreement.csv` | Per-kind agreement, Cohen kappa, unmet-requirement/error-presence precision, recall and F1 |
| `paired_model_scores.csv` | Paired score changes; B/F equal-weighted, A separate |
| `ranking_agreement.csv` | Spearman and Kendall on complete matched model frames |
| `condition_contrasts.csv` | Whether E2−E1 or E3−E1 changes magnitude or sign between judges |
| `own_family_excess.csv` | Relative own-family score excess after subtracting general generosity; descriptive, not proof of bias |
| `all_judges_common_coverage.csv` / `all_judges_common_scores.csv` | Same observations shared by every judge |
| `disagreements.csv` | Criterion disagreements for inspection |

General robustness is principally Luna versus Opus under the recommended scope. Full three-judge C11 comparisons are available. Do not describe a small broad three-way intersection as a full three-judge general evaluation. Missing judgments are not zero-quality answers. Original whole-answer unscorable handling is preserved in score aggregation; available criterion labels can still be reported separately.

Compare positive requirements, local errors and inherited errors separately. C11 has no inherited checks in the current rubric; zero applicable checks is not a zero propagation rate. A propagation claim needs a separate parent/child chain review. Parent context is supplied privately for that later review and is not silently added to the formal judge-comparison input.

## 7. A small repeat audit to separate instability from judge differences

Step 4 already selected the repeat sample before machine comparisons. All three judges cover the human core. After the first pass, run one separate repeat per judge:

```powershell
foreach ($j in @("gpt6_luna_judge", "claude_opus5_high", "gpt6_astra_high")) {
    & $hb scripts/heerbench_extra_judges.py run --items "$X/repeat_sample/items.jsonl" --config "$X/judges.json" --judge $j --replicate 2 --concurrency 3 --out "$X/repeat_$j"
    if ($LASTEXITCODE -ne 0) { throw "Repeat audit failed." }
}
& $hb scripts/heerbench_judge_analysis.py stability --items "$X/repeat_sample/items.jsonl" --first $ratings --repeat "$X/repeat_gpt6_luna_judge/ratings.jsonl" "$X/repeat_claude_opus5_high/ratings.jsonl" "$X/repeat_gpt6_astra_high/ratings.jsonl" --out reports/judge_stability
```

This is 66 extra calls, distinct from invalid-response retries. Keep the first valid original verdict for the reported production score; never select the more favorable repeated decision.

## 8. Import and judge the colleague's two DeepSeek/high C11 conditions

Use `manual_inputs/C11_deepseek_high/no_umt.zip` and `umt.zip`, each containing actual answer files under E1/E2/E3, for example `E1/HB-C11-A001.txt`. Wrapper directories are allowed. Alternatively supply JSONL files with one object per actual observation:

```json
{"question_id":"HB-C11-A001","condition":"E1","repetition":1,"answer_text":"The original complete answer","state":"succeeded"}
```

Optional JSONL fields include `actual_prompt`, `actual_parent_answers` (question-ID to actual supplied parent text), and `output_limit_reached`. Original inputs are copied into the separate import folder. UMT/prompt text is not automatically inserted into the judge contract.

```powershell
New-Item -ItemType Directory -Force manual_inputs/C11_deepseek_high | Out-Null
Copy-Item docs/c11_deepseek_metadata.example.json manual_inputs/C11_deepseek_high/metadata.json
# Complete known metadata fields before the following import.
& $hb scripts/import_c11_pairs.py --no-umt manual_inputs/C11_deepseek_high/no_umt.zip --umt manual_inputs/C11_deepseek_high/umt.zip --metadata manual_inputs/C11_deepseek_high/metadata.json --source-segment "$sourceSegment" --out "$X/c11_deepseek_high"
```

This creates distinct `no_umt` and `umt` variants of DeepSeek V4 Flash/high. It does not reuse the old Qwen D0/D1/D2 importer or overwrite the main DeepSeek model. It reports actual matched/unmatched observations; it does not assume your colleague generated all 74 per condition. An empty export defaults to missing data; JSONL may explicitly record a genuinely returned empty answer as `succeeded`.

```powershell
foreach ($j in @("gpt6_luna_judge", "claude_opus5_high", "gpt6_astra_high")) {
    & $hb scripts/heerbench_extra_judges.py run --items "$X/c11_deepseek_high/items.jsonl" --config "$X/judges.json" --judge $j --concurrency 3 --out "$X/colleague_$j"
    if ($LASTEXITCODE -ne 0) { throw "Colleague judging failed." }
}
$colleagueRatings = @("$X/colleague_gpt6_luna_judge/ratings.jsonl", "$X/colleague_claude_opus5_high/ratings.jsonl", "$X/colleague_gpt6_astra_high/ratings.jsonl")
& $hb scripts/heerbench_judge_analysis.py paired --items "$X/c11_deepseek_high/items.jsonl" --ratings $colleagueRatings --out reports/c11_deepseek_umt
& $hb scripts/heerbench_judge_analysis.py compare --items "$X/c11_deepseek_high/items.jsonl" --ratings $colleagueRatings --subsets colleague --out reports/c11_deepseek_judges

& $hb scripts/heerbench_judge_analysis.py human-prepare --items "$X/pool/items.jsonl" --core 0 --colleague-items "$X/c11_deepseek_high/items.jsonl" --colleague-pairs 6 --blind-prefix UMT --out "$X/human_colleague"
```

The paired analysis also writes `paired_answer_scores.csv` (each question/condition/repetition, including answer character counts) and `paired_stage_scores.csv` (A, B and F separately in each E condition).

Both experts assess the same six matched pairs, 12 answers each. This packet has no UMT/arm labels or machine verdicts.

The effect is UMT minus no UMT for the same question, E condition and repetition, separately under each judge. Report A and B/F and each E condition; inspect individual B and F differences where needed. For a clean ablation, model/reasoning, sampling, scenario, output allowance, tools and parent protocol must match except for UMT. Keep unknown metadata unknown. If UMT includes benchmark solutions/reference answers, describe reference-assisted performance instead of an independent reasoning improvement. If other settings differ, report a paired case comparison with those limitations. E3 includes the UMT effect through changed earlier answers; it is not only the direct effect on the final prompt. One scenario and one generation per condition do not establish a general UMT benefit.

## 9. Compare the two independent humans with the judges

Preserve both completed initial CSV files. Before discussion/adjudication:

```powershell
& $hb scripts/heerbench_judge_analysis.py human-compare --panel "$X/human_core" --ratings $ratings --out reports/human_core_initial
& $hb scripts/heerbench_judge_analysis.py human-compare --panel "$X/human_diagnostic" --ratings $ratings --out reports/human_diagnostic_initial
& $hb scripts/heerbench_judge_analysis.py human-compare --panel "$X/human_colleague" --ratings $colleagueRatings --out reports/human_colleague_initial
```

Then discuss disagreements and complete each packet's separate `adjudicated.csv`. Preserve original labels. Two humans have no majority when they disagree; unresolved items may remain unscorable. Re-run into new report directories, adding `--adjudicated`:

```powershell
& $hb scripts/heerbench_judge_analysis.py human-compare --panel "$X/human_core" --ratings $ratings --adjudicated "$X/human_core/adjudicated.csv" --out reports/human_core_adjudicated
# Repeat the same pattern for the diagnostic and colleague packets.
```

`human_reference_metrics.csv` puts each human reference on the correct side of precision/recall. Report original human–human agreement, judge–human1, judge–human2, and later adjudicated comparisons. The human initial-agreement subset is a useful supplementary view but excludes difficult disagreements; it is not the whole-panel gold reference. The diagnostic/UMT samples remain separate from the core. Record reviewers' qualifications and whether they helped construct the benchmark.

## 10. Write the conclusions supported by these analyses

1. Primary benchmark: original Luna/medium scores and actual generation/scoring coverage.
2. General robustness: matched Luna–Opus sample across all scenarios, rankings and E-condition effects.
3. C11: all saved answers under three judges, semantic-equivalence disagreements, effect reversals and targeted human evidence.
4. Measurement quality: fresh two-expert agreement; unmet-requirement detection and local/inherited error detection reported separately, with actual positive/error counts.
5. Bias sensitivity: descriptive own-family excess and human-reference residuals where sample sizes allow. High OpenAI scores alone do not prove favoritism; high cross-judge agreement does not prove correctness.
6. Colleague ablation: paired no-UMT/UMT differences under each judge, complete metadata/missingness and within-C11 limitations.
7. Stability: first versus repeated judgment, separate from technical retries.

The optional analysis `--bootstrap 1000` resamples connected chain/question components inside the observed scenarios. It is conditional on these scenarios and fixed generations; it does not quantify across-scenario or repeated-generation uncertainty. The main report's scenario bootstrap answers a different question. Do not treat hundreds of criterion rows inside 66 answers as hundreds of independent observations. With rare errors, report TP/FP/FN counts and the limits of subgroup precision. Close rankings or E3 effects that change with the judge should be described as sensitive, not settled by selective replacement of individual scores.

If changing the primary scoring method becomes justified, make a separately named, uniformly regraded analysis of its prespecified scope and retain the original baseline. The current toolkit supports that sensitivity work without regenerating targets.

## Research sources

- MA-Bench, Sections 5.5–5.6 and Appendix K: https://arxiv.org/html/2610.19138v1 . Same-prompt alternate judges, pairwise agreement/kappa, rank correlation, own-family excess, independent expert panel, and a repeat audit. Its stronger alternate judge did not automatically agree better with experts. Our sample sizes and two-human design are adaptations, not a reproduction of its four-person study.
- MA-Bench released protocol/data: https://huggingface.co/datasets/ScaleAI/MA-Bench . In contrast to its packet-free grader, HEERBench already supplies scenario context for source-fidelity checks; keep the HEERBench contract unchanged across the new judges.
- Play Favorites: https://arxiv.org/abs/2508.06709 . Distinguishing self/family preference from actual model quality requires explicit assumptions and independent reference evidence.
- OpenAI batch cancellation: https://developers.openai.com/api/reference/python/resources/batches/methods/cancel . Cancellation may remain pending before terminal partial results are available.
- GPT-6 Astra effort: https://developers.openai.com/api/docs/models/gpt-6-astra . `high` is supported.
- Claude Opus 5: https://platform.claude.com/docs/en/models/opus-5/overview and https://platform.claude.com/docs/en/build-with-claude/effort . Adaptive thinking with high effort is supported.

## Verification and remaining inputs

The toolkit was exercised locally with synthetic journal data: the 77/74/144 selections, lightweight full-frame sampling, 66-answer two-human packets, hydration and deduplication, answer/rubric preservation, malformed-response retries, valid-unscorable stopping, resume without duplicate calls, and comparison/missingness behavior. No live inference calls were made. PowerShell itself and live provider execution were not available for native Windows validation.

The user-side journals, original calibration-file locations, completed human labels and the colleague's actual exports are not present in this package. Run the commands against those real inputs. The package contains code and instructions, not new experimental findings or fabricated human annotations.
