# Judge-only restart after v1.0.1 output truncation

Apply the replacement files at the repository root (overwrite only the matching files). Stop the old judging process first. Preserve all original generation and judge journals. The primary judge changes to GPT-6 Luna, medium reasoning effort, maximum 16,384 output tokens including reasoning, 30-minute explicit prefix caching and native batch transport. Default secondary fraction is zero; the optional profile is not automatically invoked. The dataset, target answers, prompts, scoring rules and exact-quote checks are unchanged.

From the existing repository root, run in PowerShell:

```powershell
$env:PYTHONUTF8 = "1"
$hb = ".\.venv\Scripts\python.exe"
& $hb -m heerbench validate
$old = "reviews/judge_v101"
$new = "reviews/judge_v102"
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

The first judge call submits native batch jobs and returns without waiting. When they finish, repeat `judge` to collect them and submit any automatically eligible retries. Repeat until there are no pending/submitted/running requests; investigate uncertain or failed requests rather than resetting the journal. Native batch completion timing and cache hits are provider-dependent. A larger cap is not a fixed charge, and the three-attempt limit and exact-quotation rule still apply.

```powershell
& $hb -m heerbench calibration-report "$new/pooled_run" --panel $new --split development
```

Inspect protocol errors, missing coverage and development agreement before accepting the configuration. Then, after freezing it, run the held-out report:

```powershell
& $hb -m heerbench calibration-report "$new/pooled_run" --panel $new --split heldout
```

Keep the original expert worksheet unchanged. Compare agreement, kappa, criterion/error detection, coverage, and actual usage/costs. The change was prompted by technical failures; any further tuning on already revealed held-out agreement requires a fresh independent validation panel. Approval is not automatic. Use the new template, actual expert acceptance, configuration digest, and report hash; retain `human_review` metadata from `selection.private.json` or `judge_approval.hashes.json`.

The old main study is incompatible with the new frozen software/judge settings. Preserve it. For new main plans use a new study name, e.g. `conference_v102`; do not copy an old frozen run into the new study or manually change its hashes. This patch reuses only the calibration answers, not existing incomplete main generation. The old study directory may contain paid observations and is best archived, not deleted.
