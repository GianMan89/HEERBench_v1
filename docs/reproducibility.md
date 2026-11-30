# Reproducibility and publication record

## Frozen experimental identity

Planning freezes the corpus fingerprint, selected complete chains and question
union, direct parent IDs, generator and judge prompts, model profiles, price
snapshot, output caps, inference parameters, selection seed, request order and
explicit repetition IDs. The manifest records the source-code hash, Python
version and platform. The corpus fingerprint is computed from the loaded experimental data, not from a repository-wide checksum list. Documentation, original PDF assets and publication metadata do not affect it. The structural validator and frozen plan checks run before execution.
A resume uses its existing configuration and rejects changes to the frozen
scientific inputs. The planning-time software hash is provenance only, not a
resume gate. Google/Gemini now defaults to synchronous requests; old batch
responses retain their original execution mode and cost. API key values are never frozen.

Use `pilot_v1` for the fresh two-model, one-repetition pilot and `conference_v1`
for the main collection. Both main model pools use the same three-repetition
protocol. New models and repetitions can be added as immutable segments without
rewriting completed observations. The repetition count is the desired total for
each selected model, as described in [`incremental_reporting.md`](incremental_reporting.md).

Every target request retains the complete model-visible scenario. E1 has no parent
answer, E2 supplies reference parent answers, and E3 supplies preceding generated
answers from the same model and repetition. There is no hidden web search,
retrieval or scenario-specific assistance. Scoring keys and authoritative solution
sources enter judge requests, with only the stated E2 parent references supplied
to targets. C11 follows the same separation of roles.

## Records retained for inspection

Each segment includes the following records.

| Record | Reproducibility purpose |
| --- | --- |
| `config.frozen.json`, `manifest.json`, `plan.jsonl` | Protocol, hashes, dataset/model selections, planned denominator, condition and repetition IDs, direct parent question/request IDs |
| `blobs/` | Content-addressed exact system, scenario and task prompt text, plus frozen judge contracts and other referenced text |
| `journal.sqlite`, `events.jsonl` | Durable task state, attempt counts, timestamps, batch handles, errors and explicit recovery events |
| `generation.jsonl` | Candidate answers, prompt-blob references, requested/returned model identities, termination flags, raw provider responses, usage and estimated charges |
| `judgements.jsonl` | Primary/secondary judge identity, candidate linkage, criterion verdicts, error checks, quotations, scoring outputs and protocol-attempt history |
| Calibration and report directories | Expert labels, sample assignment, development/held-out split, acceptance decision, derived metrics and source-run ledger |

Large prompts are stored once by content hash and referenced from records. These
references preserve the actual text; they are not summaries. Back up complete run
directories, including blobs and the durable journal. Exported reports alone are
insufficient to reconstruct every request. Authentication material is excluded or
redacted as described in [`credentials.md`](credentials.md).

## Stochasticity and failure treatment

The selection seed fixes task selection and ordering. It does not make hosted
model inference deterministic. Model-specific inference settings remain fixed
across conditions and repetitions. Default reasoning behaviour may differ across
models and is part of the serving configuration. Retain returned model IDs,
known backend/precision, collection dates and provider-managed revision status.
A stable public model name does not prove unchanged internal weights.

Context checks include the full prompt and output allowance. The default estimate
is not an exact provider tokenizer. Actual usage and any context rejection remain
visible, and documents are never silently truncated. Transport uncertainty is
separate from an incorrect analytical answer.

A valid target-provider response is retained once, including an empty, refused,
truncated or incorrect answer. Its content score does not determine whether a
subsequent E3 task runs. A missing upstream response blocks descendants because
there is no answer to pass. Judge scoring occurs separately from target generation.

Invalid judge protocol responses permit **at most three total attempts** with the
same frozen request. The first valid judgement is accepted, including a valid
unscorable judgement. Invalid outputs and available usage remain in the history.
Neither transport retries nor judge-format retries count as new experimental
repetitions. Missing and unscorable outcomes remain explicit in coverage and
planned denominators.

## Human reference and source authority

The default judge-validation panel contains 60 responses assessed by one military
expert, with 10 development responses and 50 held-out responses. The judge is
frozen before held-out judge evaluation. Report the actual completed sample, the
expert's role in constructing the corpus and any AI-assisted drafting followed by
expert review. Single-expert labels do not establish inter-human agreement or
independent expert consensus. Both judges can be compared on the same panel using
separate role reports. One call per judge and answer does not
measure judge repeatability. A larger target-model experiment does not enlarge
this human reference sample.

The C11 Taktikzentrum solution is the stipulated authoritative reference. Source
publication permission and source authority are distinct from validation of the
English translations, question formulations and evaluation annotations. Report
which reviews actually occurred. Neither technical validation nor a translated
reference can be described as a new independent military validation by itself.

## Reproducing reports and publishing results

The corpus contains eleven scenario clusters. Shared questions and repetitions
must not be counted as additional independent scenarios. Preserve source-corpus
metadata and report scenario-level results alongside aggregates. The German
scenario and the adapted MA-Bench scenarios differ in more than nationality, so
their contrast does not isolate a national planning-process effect.

Archive the code release, dependency constraints, experimental corpus and provenance
ledger, frozen configurations, complete planned requests, collected responses,
judge records, human reference/acceptance record and analysis outputs. Record
actual model versions, settings, deviations, missingness, usage and price dates.
Provider invoices establish final expenditure. Dated token estimates do not.
Keep pilot findings separate from main results.

The software implements Windows and POSIX file locking. Consult
[`PILOT_WINDOWS.md`](PILOT_WINDOWS.md) for PowerShell setup and the repository
validation record for checks actually executed. An offline mock or configured CI
job is not proof of live endpoint access or scientifically valid judge decisions.

Combined reports preserve source segment hashes and never renumber repetitions.
Their compatibility checks and acceptance labels are described in
[`incremental_reporting.md`](incremental_reporting.md). An acceptance label
records the stated expert decision, not independent certification. A public
release should identify its actual repository commit and archival location.
No public upload is performed by the experiment CLI.
