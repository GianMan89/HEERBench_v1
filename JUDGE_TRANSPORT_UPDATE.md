# HEERBench judge transport update

Apply on top of HEERBench v1.0.1 with the v103 evidence-ID, in-place and concurrency updates. This archive contains only four replacement Python source files, the focused offline test, and this note. Do not replace runs, reviews, configs, prompts, data, or journals. Stop existing local HEERBench writers before extracting the archive directly into the repository root. If your Python installation is not editable, reinstall with `python -m pip install -e .` from that root (use the existing environment). Check `python -m heerbench judge --help` for the new options.

## Windows PowerShell

Run from the existing repository root with `$hb` set to your existing HEERBench Python interpreter. Adjust the download path if necessary.

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\HEERBench_judge_transport_update.zip" -DestinationPath . -Force
& $hb -m heerbench judge --help
& $hb -m heerbench judge --study conference_v103_r1 --cancel-batches
```

The cancellation command polls only recorded judge batches, requests cancellation of selected OpenAI jobs in `in_progress`, and collects terminal results. It never dispatches new inference. It leaves validating, finalizing, and cancelling jobs to settle and does not cancel generation jobs, unrelated studies, or other providers. Run the same command again until outstanding judge batch jobs are collected. Do not use the old unqualified `judge` command during the transition. Cancellation can take up to ten minutes according to OpenAI's API reference; if a provider state does not settle, inspect it rather than resetting the journal.

```powershell
& $hb -m heerbench status --study conference_v103_r1
& $hb -m heerbench judge --study conference_v103_r1 --resume-only --transport standard --concurrency 5 --max-requests 10
& $hb -m heerbench judge --study conference_v103_r1 --resume-only --transport standard --concurrency 5
& $hb -m heerbench status --study conference_v103_r1
```

`--resume-only` operates on previously prepared judge tasks, even when other models in the study still have unfinished generation. It does not create additional judge tasks. `--transport standard` is a per-invocation override; continue to supply it. `--max-requests 10` limits new attempts, not collected results. The override collects terminal batches first and will not dispatch standard requests in a segment with unresolved selected batch jobs. `--concurrency 5` uses the existing parallel standard implementation. Increase only if your provider rate limits permit it.

For generation-complete models with no prepared judge requests, use normal preparation with the same override, for example (adjust model selection to the current status and approval paths to your local files):

```powershell
& $hb -m heerbench judge --study conference_v103_r1 --models glm53 mistral_medium35 --transport standard --concurrency 5 --approval reviews/judge_v103/judge_approval.json --heldout-report reviews/judge_v103/judge_heldout_report.json
```

The frozen configuration and request payload are unchanged. Cancellation is checked against provider request counts before absent outputs are treated as unfinished. Valid returned judgements (including valid unscorable judgements) are preserved. Unfinished cancelled requests are requeued only below the existing three-attempt limit (original submissions count as attempts). Other errors, expired batches, uncertain submissions, and already-collected failures are not automatically recovered. If provider result files/counts disagree, the patch stops rather than resend ambiguous work. Mixed batch/standard transport and unquantified prior attempts remain auditable; standard requests use standard prices and rate limits.

Validation: 57 targeted offline tests passed (test_judge_transport.py, test_judge_retries.py, test_concurrency.py, test_batch_runner.py, test_providers.py, test_studies.py). The cancellation/collection tests used in-process HTTP mocks; no paid inference or real cancellation was performed. The user's current live journal has not been inspected.
