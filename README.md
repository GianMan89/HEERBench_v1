# HEERBench v1.0.1

**Scenario-based evaluation of large language models for military command and staff decision support.**

HEERBench evaluates observable analytical outputs using **Ansprechen–Beurteilen–Folgern (ABF)**, operationalised as **Identify, Assess and Conclude**. The release combines ten MA-Bench scenarios with the English adaptation of the historical German training exercise *Verteidigung 92/93*. Every question belongs to a complete ABF chain. Shared questions are represented once in a dependency graph.

**Start here:** [Windows pilot and full experiment instructions](docs/PILOT_WINDOWS.md). The package contains the dataset, sources, reference outcomes, evaluation software and analysis procedures. Real experimental outputs and expert judge-validation results must be produced by running the study; software verification is reported separately in [VALIDATION.md](VALIDATION.md).

This update changes the judges and their cacheable request layout. Extract it into a fresh project folder and start a new pilot. Keep earlier results in their original folder; frozen runs and judge approvals from the previous release are not the new experiment. The dataset and target-generation settings are unchanged. See [release notes](CHANGELOG.md).

## Dataset

| Corpus | Scenarios | A | B | F | Questions | Complete chains |
|---|---:|---:|---:|---:|---:|---:|
| MA-derived | 10 | 175 | 147 | 166 | 488 | 150 |
| German C11 | 1 | 14 | 11 | 9 | 34 | 9 |
| **Combined** | **11** | **189** | **158** | **175** | **522** | **159** |

The ten MA-derived scenarios retain all 488 accepted questions, reference answers, criteria and their 150 chains. The review of all 166 MA-derived F tasks found no substantive changes required by the broader action-oriented definition of Folgern. Specific information acquisition and verification tied to a decision are valid F outcomes. Merely expressing uncertainty is insufficient.

C11 uses the Taktikzentrum des Heeres solution as the **authoritative exercise reference**. Its original German text and scans are preserved. English translations, decomposed criteria and analytical dependencies are traceable to those sources. Semantic equivalence is accepted; the evaluator does not substitute another tactical solution. Source publication permission was confirmed by the project owner. Historical scan labels are retained as part of the originals.

Read [dataset construction](data/heerbench_v1/method/CONSTRUCTION_METHOD.md), the [C11 documentation](data/heerbench_v1/provenance/c11/README.md), the [data dictionary](data/heerbench_v1/method/DATA_DICTIONARY.md), and the [final corpus accounting](data/heerbench_v1/method/CORPUS_ACCOUNTING.md). The standalone construction validator checks source integrity, provenance mappings, graph closure and scoring-record consistency.

## Experimental design

| Condition | Current question and original scenario | Supplied direct parent outputs |
|---|---|---|
| **E1 independent** | Complete, unchanged | None |
| **E2 reference supported** | Complete, unchanged | Expected answers of the defined parent questions |
| **E3 sequential** | Complete, unchanged | The same model's actual answers from the same repetition |

A questions run once per model and repetition. B and F run under all three conditions. An A output can feed several E3 questions without another call. E2/E3 use identical neutral labels. The model may challenge preceding analysis against the original packet. Each call starts in a fresh context containing only the defined direct parents; this is not an accumulating chat.

The main design uses **three repetitions**, one primary judge per answer, with secondary judging disabled by default. The pilot uses one repetition, two models and two complete chains per scenario. The current full corpus requires **1,188 target-generation requests per model and repetition**; the selected pilot requires **388 across its two models**. These counts exclude judging and retries.

The primary study covers independent performance and dependence on preceding outputs. Web access, external retrieval, prepared assistance modules, output-format ablations, multiple-choice companions, source-degradation experiments and reasoning-mode ablations are outside the main experiment. All eleven scenarios use the same support policy and runner.

See the [scientific protocol](docs/protocol.md), [judge preparation](docs/judging.md), [metrics](docs/metrics.md) and [paper methods description](docs/paper_methods.md).

## Install

From PowerShell in the extracted repository root:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c constraints.txt -e ".[test,plots]"
.\.venv\Scripts\python.exe -m heerbench validate
```

The standalone construction/provenance audit is optional (`python data/heerbench_v1/scripts/validate_dataset.py` using the same environment). Documentation and original PDF assets are excluded from the runtime corpus fingerprint. The historical Unterrichtsmappe is cited but not distributed in full.

No activation command is required. Python 3.11 or later is supported by the package; the verification environment is recorded in `VALIDATION.md`. Linux/macOS users can use a virtual environment and replace the Windows executable path with its `python` executable. Keep `data/`, `configs/` and `prompts/` alongside the source package.

For an offline software check:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m heerbench demo --out runs/offline_demo
```

The demo uses synthetic unscorable responses and no network calls. Its outputs must not be reported as model results.

## API keys

Enter one plain-text key per file. The supplied files are empty and gitignored.

| File | Service |
|---|---|
| `secrets/openrouter.key` | Hosted target models, including both pilot models |
| `secrets/openai.key` | OpenAI targets and the primary judge |
| `secrets/anthropic.key` | Claude targets and the secondary judge |
| `secrets/google.key` | Gemini targets |

Only keys needed for selected targets/judges are read. There is no environment-variable fallback. Keys are excluded from logs, frozen configurations and release archives. See [credentials](docs/credentials.md).

## Model pools

| Pool | Contents |
|---|---|
| `default` | Eleven cost-oriented targets from OpenAI, Anthropic, Google, Qwen, DeepSeek, Mistral, Meta and NVIDIA |
| `frontier` | Fifteen optional targets, including the requested larger/frontier profiles from additional providers |
| `pilot` | Qwen3.5-9B and Gemma 4 31B, selected from the default pool |

There are **25 distinct target profiles** across the two main pools because Gemma 4 31B occurs in both. **Grok is excluded.** The primary judge is GPT-6 Luna (`gpt6_luna_judge`); Luna uses medium effort and a 16,384-token maximum output budget, including reasoning. Claude Haiku 5.5 (`claude_haiku55_judge`) remains an optional secondary profile, with a default sample fraction of zero. Target profiles are unchanged. Luna is also a tested target; disclose possible self-preference. Model IDs, inference settings, context limits and dated rate cards are explicit in [the catalogue](docs/model_catalog.md). A configured endpoint is not proof of account access, available credits or future provider availability.

```powershell
.\.venv\Scripts\python.exe -m heerbench models --group default
.\.venv\Scripts\python.exe -m heerbench models --group frontier
```

## Fresh pilot

Planning, credential checking and estimating are offline; the `run` command without `--plan-only` makes paid calls.

```powershell
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot_v103 --repetitions 1 --plan-only
.\.venv\Scripts\python.exe -m heerbench preflight --study pilot_v103 --credentials
.\.venv\Scripts\python.exe -m heerbench estimate --study pilot_v103
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot_v103 --repetitions 1
.\.venv\Scripts\python.exe -m heerbench status --study pilot_v103
```

An optional `--max-requests 5` caps a first paid dispatch check. Resume using the same study/model/repetition command. To start another independent pilot, choose another study name. Previous project folders and results are not overwritten.

After generation, prepare the single-expert judge panel:

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-prepare --study pilot_v103 --out reviews/judge_v103
```

The panel contains **60 distinct answers**, with **10 development and 50 held-out answers**. Follow [the complete judging instructions](docs/judging.md) to label one `reviewer_1.csv`, calibrate and freeze the primary judge, then inspect held-out agreement. This schedules 60 primary calibration requests. To reuse a completed v1.0.1 pilot and its expert worksheet after the budget correction, follow [the judge-only restart instructions](docs/JUDGE_RESTART.md). Newly generated answers require new expert labels. Held-out selection seeks coverage of each scenario and ABF stage; achieved coverage is exported. Whole connected components do not cross the split. Ten development answers cannot cover every scenario.

## Main experiments and incremental models

The study can be built one model at a time. `--repetitions` means the desired **total**, not extra repetitions. Successful requests are retained and not regenerated.

```powershell
.\.venv\Scripts\python.exe -m heerbench run --study conference_v103 --models qwen35_9b --repetitions 3 --plan-only
.\.venv\Scripts\python.exe -m heerbench preflight --study conference_v103 --models qwen35_9b --credentials
.\.venv\Scripts\python.exe -m heerbench estimate --study conference_v103
.\.venv\Scripts\python.exe -m heerbench run --study conference_v103 --models qwen35_9b --repetitions 3
```

Alternatively select `--group default` or `--group frontier`. `configs/frontier.yaml` is also provided. A later call with `--models gpt6_astra --repetitions 3` adds that model to the same study. The corpus, prompts, conditions and an existing model's deployment must remain unchanged. Repetition totals can be increased explicitly.

The main configuration uses native batch execution for OpenAI and Anthropic. Google/Gemini and OpenRouter run synchronously at standard rates. Existing Gemini batches remain collectable with the same run command. Batch commands can return while jobs are still pending; repeat the command to collect completed jobs and advance dependent waves. `status` shows jobs and request states.

Use `--concurrency 10` on `run` or `judge` for up to ten simultaneous standard API calls per invocation. Native batches are unchanged; the default is one standard call at a time. E3 children wait for committed parent results, and completed responses are retained. With parallel standard execution, Ctrl+C stops new admissions and waits for in-flight calls to be recorded before returning. Provider capacity and rate limits may require a smaller concurrency. Do not run multiple writers in the same segment.

Once the selected target generations are complete and the judge has a recorded held-out acceptance:

```powershell
.\.venv\Scripts\python.exe -m heerbench judge --study conference_v103 --models qwen35_9b --approval reviews/judge_v103/judge_approval.json --heldout-report reviews/judge_v103/judge_heldout_report.json
.\.venv\Scripts\python.exe -m heerbench report --study conference_v103 --out reports/conference_v103 --plots
```

For an individual model report, add `--models qwen35_9b` to the report command. Omit `--models` to report the entire study. The report includes condition contrasts, coverage, shared-chain outcomes and separate MA-derived/German-source summaries. The primary aggregate gives scenarios equal weight. One German scenario is not a sample for national doctrinal comparisons.

## Records and failure handling

Each segment retains the corpus/configuration hashes, complete request plan and planning-time software hash. Code updates do not prevent resuming an existing plan; do not alter the actual scientific settings or existing results. Records retain exact prompt components, parent question/response IDs, raw returned answers, provider metadata, usage, costs, latency, output flags, judge results and attempt histories. `generation.jsonl` and `judgements.jsonl` are readable exports; `journal.sqlite` and content-addressed `blobs/` retain the underlying records.

Judge requests cache the shared complete scenario documents before the changing answer and rubric. OpenAI uses a 30-minute cache and Anthropic a one-hour cache. Requests are grouped by scenario, but actual cache hits depend on the provider, timing and batch execution. Forecasts assume misses and include applicable write charges; observed usage records reads and writes. Full source information is retained.

Invalid judge responses can be retried using the identical frozen request, with **at most three total automatic attempts including the first**. The first protocol-valid response is accepted even if unfavourable or unscorable. Every returned attempt and its reported usage is kept. Retries are not repetitions. Technical failures never become content-error verdicts by default.

Credential/quota errors, uncertain batch submissions, invalid judge output and valid `unscorable` judgments remain distinguishable. See [judging](docs/judging.md), [providers](docs/providers.md) and [reproducibility](docs/reproducibility.md). Do not repair runs by editing their journals or frozen files.

## Repository map

| Path | Purpose |
|---|---|
| `data/heerbench_v1/model_input/` | English packets and model-facing questions |
| `data/heerbench_v1/reference/` | Answers, criteria, alternatives, errors, sources and graph |
| `data/heerbench_v1/provenance/` | Source records, original rubrics and German source documentation |
| `data/heerbench_v1/method/` | Construction method, dictionary and corpus accounting |
| `configs/`, `prompts/` | Frozen study settings and prompt templates |
| `src/heerbench/` | API execution, studies, judging and reporting |
| `docs/` | Reviewer-facing protocol and practical workflows |
| `tests/` | Offline contract and integration checks |
| `scripts/` | Release validation and credential-safe packaging |

## Citation and distribution

`CITATION.cff` identifies this release without inventing a paper DOI. Cite the HEERBench paper once available and MA-Bench for its original scenarios and rubrics. Source attribution and distinct software/data terms are in `NOTICE.md` and `LICENSES/DATA.md`.

Build an archive with `python scripts/package_release.py --output ../HEERBench_v1.0.1_public.zip --prefix HEERBench`. It excludes local runs, reviews, environments, credentials and the full historical Unterrichtsmappe PDF, and inserts four empty key placeholders. `.gitignore` alone does not protect a manually created ZIP.
