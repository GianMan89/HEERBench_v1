# Incremental experiments and combined reports

Models and repetitions can be collected in separate immutable segments. Compatible
observations are combined without changing source runs or issuing additional
model calls. Use `pilot_v1` for pilot work and `conference_v1` for the main study.

## Add models and repetitions

The main and frontier configurations have identical data, conditions, judge
settings and generation settings. They differ only in the selected model pool.
A model from either pool can therefore join the same main study.

The following example plans one default model for one repetition. Planning and
estimation make no API calls. Removing `--plan-only` executes the selected work.

```powershell
heerbench run --study conference_v1 --config configs/main.yaml --models qwen35_9b --repetitions 1 --plan-only
heerbench preflight --study conference_v1 --models qwen35_9b --credentials
heerbench estimate --study conference_v1
heerbench run --study conference_v1 --config configs/main.yaml --models qwen35_9b --repetitions 1
heerbench status --study conference_v1
```

Native batches may remain pending after a command returns. Repeat the same `run`
command to poll, collect and continue the dependency graph. Completed answers are
retained. The model filter applies to the selected target models.

To complete the planned three repetitions and optionally add a frontier model,
use the same study name. Review the new plan and estimate before execution.

```powershell
heerbench run --study conference_v1 --config configs/main.yaml --models qwen35_9b --repetitions 3 --plan-only
heerbench run --study conference_v1 --config configs/frontier.yaml --models gpt6_astra --repetitions 3 --plan-only
heerbench estimate --study conference_v1
```

Each `--repetitions N` value is a **desired total per selected model**, not N extra
repetitions. The first command adds only missing repetitions 2 and 3. The second
adds the selected frontier model. Existing segments are not rewritten, and global
repetition IDs remain unchanged. Execute each selection by repeating its command
without `--plan-only`. Selecting both entire groups does not duplicate the shared
Gemma profile within the study.

Target generation does not require judge acceptance. After the judge-validation
workflow, score completed responses using the documented approval and held-out
report options in [`judging.md`](judging.md) and
[`PILOT_WINDOWS.md`](PILOT_WINDOWS.md). Judging remains associated with the original
generation segments. There is no need to recollect target answers merely to score
a later model alongside earlier ones.

## Produce a combined report

```powershell
heerbench report --all-runs --runs-root runs --study conference_v1 --out reports/conference_v1 --bootstrap 10000
```

Add `--plots` if the optional plotting dependencies are installed. Omit `--study`
only when intentionally discovering all studies. The report separates incompatible
protocols, including pilot and full evaluations, instead of averaging them.
Reporting can be repeated without API keys.

The output contains `index.md` and `index.json`. Each `protocol_<digest>/` directory
contains the results and their provenance.

| Output | Contents |
| --- | --- |
| `report.md`, `analysis.json`, CSV tables | Coverage, task scores, matched condition contrasts, chain outcomes and dependency transitions |
| `compatibility.json`, `model_configurations.json` | Shared scientific protocol and each target deployment's settings |
| `source_run_ledger.json` | Source segments, dates, study IDs, configuration/plan/software hashes, observed model versions, repetition IDs and judge-validation status |
| `merged_plan.jsonl`, `merged_primary_results.jsonl` | Exact consolidated analysis inputs |
| `duplicate_snapshots.json` | Identical recorded snapshots excluded from double counting |

Original segments retain full prompts, raw provider outputs, judge contracts,
usage and attempt history. Reports refer to those records rather than creating
new observations.

## Compatibility and counting rules

| Property | Rule |
| --- | --- |
| Corpus and selected tasks | Identical corpus fingerprint, complete chain selection and question union |
| Experimental protocol | Identical conditions, generator/judge prompts, output budgets, sampling settings and pilot/full scope |
| Scoring | Identical primary/secondary deployments, schema, scoring version and secondary-sampling policy |
| Target models | Different models may be added; one label must retain the same endpoint, backend, precision, revision and inference settings |
| Repetitions | Explicit non-overlapping logical observations; no renumbering |
| Metadata | Price cards, credential locations and display names do not define scientific compatibility |
| Software | Source hashes are retained; differing hashes require review before a publication pool is accepted |

A common study name does not override these checks. Changed returned model
identities or judge version drift can prevent consolidation. Stable IDs still
cannot exclude silent changes to provider-managed weights, so collection dates
must be reported. The index identifies differences between protocol groups.

An A question is physically generated once under E1 per model/repetition and
reused in the chain views. Questions shared by several chains do not become extra
generations or independent observations. Parent links must retain the correct
model, repetition, question and upstream condition.

Every planned request stays in the denominator. Unstarted requests are pending;
transport failures and unscorable judgements are distinct from failed content
criteria. Reports include observed scores, scoring coverage and conservative
summaries assigning zero to unscored planned requests. Unequal repetitions remain
visible and are not hidden through duplication or downsampling.

Exact copied snapshots are counted once only when their frozen configuration,
plan and observations match. Conflicting copies or overlapping logical
observations are rejected. The consolidator does not choose the better or later
answer. Mock runs and calibration-only views do not add empirical target responses.

## Acceptance and interpretation

Every contributing segment must have matching accepted held-out judge validation
for the combined report to record completed expert acceptance. Otherwise the
report is provisional. A held-out metrics file alone is not acceptance, and a
mismatched acceptance record is an error. This label records the stated expert
review decision rather than certifying scientific validity.

The default reference remains one expert, 10 development answers and 50 held-out
answers. Disclose the expert's corpus-construction role and any AI-assisted label
drafting followed by review. Adding target models does not extend validation to
new model families automatically and does not create inter-human agreement.

E2 minus E3 compares fixed references with generated parent answers, including
differences in correctness, completeness, wording and length. An association
between upstream and downstream errors alone does not demonstrate propagation
of a specific error. Incremental collection preserves these interpretation limits.
Complete the intended replication schedule for publication or explain remaining
imbalance and missingness.
