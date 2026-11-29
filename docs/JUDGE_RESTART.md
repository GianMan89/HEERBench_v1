# Judge-only restart with evidence IDs (judge_v103)

Apply the replacement files at the repository root (overwrite only the matching files). Stop the old judging process first. Preserve all original generation and judge journals. The v1.0.2 judge protocol replaces model-copied quotations with numbered answer-line IDs. The harness extracts original answer text from those IDs; invalid IDs and missing required evidence still fail validation. The primary judge remains GPT-6 Luna, medium reasoning effort, maximum 16,384 output tokens including reasoning, 30-minute explicit prefix caching and native batch transport. Default secondary fraction is zero. The dataset, target answers, scoring rules, complete scenario sources and expert labels are unchanged. Do not continue the old v102 judge after applying the patch. Cancel any still-pending old provider batch through its dashboard if abandoning it; completed API calls may still incur charges.

From the existing repository root, run in PowerShell:

```powershell
$env:PYTHONUTF8 = "1"
$hb = ".\.venv\Scripts\python.exe"
& $hb -m heerbench validate
$old = "reviews/judge_v101"
$new = "reviews/judge_v103"
New-Item -ItemType Directory -Path $new -ErrorAction Stop
Copy-Item "$old/selection.private.json", "$old/selection.json", "$old/reviewer_1.csv" -Destination $new
& $hb -m heerbench fork-judge "$old/pooled_run" --prompt prompts/judge_system.txt --config configs/pilot.yaml --out "$new/pooled_run"
Copy-Item "$new/pooled_run/judge_approval.template.json" -Destination $new
& $hb -m heerbench judge-prepare "$new/pooled_run" --selection "$new/selection.private.json" --repetitions 1
& $hb -m heerbench status "$new/pooled_run"
```

Confirm 60 pending judge requests, no old judgements, and unchanged completed pilot-generation states. If the destination already exists, choose a new name rather than overwriting it. The fork validates the original config/plan/corpus and preserves answer IDs, contents, costs and referenced blobs. It is deliberately calibration-only; no generation or recovery of generation is permitted. No files need deleting. No paid requests have been sent by the commands above.

```powershell
& $hb -m heerbench judge "$new/pooled_run"
& $hb -m heerbench status "$new/pooled_run"
```

The first judge call submits native batch jobs and returns without waiting. When they finish, repeat `judge` to collect them and submit any automatically eligible retries. Repeat until there are no pending/submitted/running requests; investigate uncertain or failed requests rather than resetting the journal. Native batch completion timing and cache hits are provider-dependent. A larger cap is not a fixed charge, and the three-attempt limit and strict evidence-ID checks still apply.

```powershell
& $hb -m heerbench calibration-report "$new/pooled_run" --panel $new --split development
```

Inspect protocol errors, missing coverage and development agreement before accepting the configuration. Then, after freezing it, run the held-out report:

```powershell
& $hb -m heerbench calibration-report "$new/pooled_run" --panel $new --split heldout
```

Keep the original expert worksheet unchanged. Compare agreement, kappa, criterion/error detection, coverage, and actual usage/costs. The change was prompted by observed technical failures across the existing 60-answer panel, not by comparison of held-out semantic verdicts with expert labels. Disclose this protocol development exposure; do not call the held-out panel untouched with respect to technical validation. Keep held-out semantic agreement hidden until the new configuration is frozen. Any further tuning based on held-out semantic agreement requires a fresh independent validation panel. Approval is not automatic. Use the new template, actual expert acceptance, configuration digest, and report hash; retain `human_review` metadata from `selection.private.json` or `judge_approval.hashes.json`.

The old main study is incompatible with the new frozen software/judge settings. Preserve it. For new main plans use a new study name, e.g. `conference_v103`; do not copy an old frozen run into the new study or manually change its hashes. This patch reuses only the calibration answers, not existing incomplete main generation. The old study directory may contain paid observations and is best archived, not deleted.
