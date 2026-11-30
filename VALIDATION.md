# Release verification — HEERBench 1.0.1

Verification date: **2026-11-28**. Checks were performed on Linux with
**Python 3.12.14**, pytest 8.4.2, NumPy 2.3.5, PyYAML 6.0.3, httpx 0.28.1,
jsonschema 4.26.0 and matplotlib 3.10.8. Installation with the supplied constraints
and editable test/plot extras succeeded. No paid API calls or live credentials
were used. These are software checks, not experimental or judge-quality results.

## Results

| Check | Observed outcome |
|---|---|
| Full software suite | **344 passed**, 52.03 seconds |
| Runtime corpus validation | Passed: 522 questions, 159 chains, 333 dependency sets, eleven scenarios |
| Standard-library construction validation | Passed with `python -S`: 2,389 positive criteria, 1,326 source links, 492 inherited and 1,218 local error links |
| Preservation against public v1.0.0 ZIP | All 69 dataset/generator files compared byte for byte are unchanged; all 25 target profiles and all model pools are unchanged |
| Judge prefix and evidence | Stable prefixes across different questions/answers in all eleven scenarios; distinct prefixes across scenarios; exact reconstruction of source payloads, including C11 authoritative references |
| Cache request plumbing | Mocked synchronous and native-batch OpenAI/Anthropic requests carry the intended explicit breakpoint and TTL |
| Separate judge profiles | Bare Luna/Haiku API names select original target profiles; judge IDs select high-effort profiles with their own cache settings |
| Two-judge calibration | Same frozen panel; idempotent preparation; separate predictions/reports; secondary reports cannot overwrite or substitute for primary approval |
| Judge retry and scoring safeguards | Existing three-total-attempt limit, exact quotations, source-fidelity checks and valid-unscorable handling pass regression tests |
| Fresh pilot CLI planning | 388 generation requests across two targets, one repetition, 22 chains and 98 questions |
| Fresh pilot context preflight | Ready for both target profiles; no credential or endpoint access was tested |
| Full default-study planning/estimation | 39,204 planned generations; new judges and cache-write categories reflected in the forecast; calibration costs separate for each judge |
| Offline end-to-end demonstration | 95 synthetic generations and 95 deliberately unscorable judge records; reports produced without network calls |
| Relative Markdown links | No unresolved links in README and top-level release guides |

The corpus fingerprint remains
`ae36f8a8e7c2710516265272bebd0e0712e765bace8485b0d7620560c563bafc`.
The two original exercise PDFs and C11 authoritative material remain unchanged.
The full historical Unterrichtsmappe remains excluded from the package.

The suite also covers immutable plans, same-model/repetition parent association,
shared-node counting, Windows-compatible locking, grouped validation sampling,
source-subset reporting and credential-safe packaging. The release helper excludes
local runs, reviews, environments and credentials and supplies four empty key files.

## Reproduce

After installation from the repository root:

```text
python -m heerbench validate
python -S data/heerbench_v1/scripts/validate_dataset.py
python -m pytest -q
python -m heerbench demo --out runs/offline_demo
```

The demonstration produces synthetic unscorable judgments and is not a benchmark
result. `docs/verification/context_preflight.json` retains the earlier target-context
snapshot; target settings and generator inputs are unchanged. Actual sequential
responses are still checked again before dispatch.

The GitHub Actions workflow supports Windows and Ubuntu with Python 3.13. Hosted
CI and native Windows execution were not run in this session. Actual API access,
returned model versions, reasoning-token usage, cache-hit rates, monetary charges
and agreement with the expert reference must be measured in the new pilot.
The updated Windows workflow uses a fresh project folder and new study names.
No expert approval, completed worksheet or empirical model result is bundled.


## Subsequent judge-only evidence-ID correction

Verified offline on Linux, Python 3.13.5, pytest 9.0.2: **356 passed, 11 subtests passed** (74.41 s). `heerbench validate` passed with unchanged dataset fingerprint `ae36f8a8e7c2710516265272bebd0e0712e765bace8485b0d7620560c563bafc`. Numbered candidate lines preserve the complete answer, including Markdown, Unicode, whitespace and line endings. Tests cover deterministic original quotation extraction, rejection of unknown/duplicate/blank evidence IDs, required evidence, source-fidelity checks, empty answers, stored-evidence tampering, judge forks and retries. The previous judge-budget patch remains in force. No live API call or native Windows execution was performed; live protocol failure incidence and semantic agreement must be measured.


## In-place maintenance update

Verified offline on Linux with Python 3.13.5 and pytest 9.0.2: **359 tests passed, 11 subtests passed** (70.79 seconds). Dataset validation passed with 522 questions, 159 chains, 333 dependency sets and the unchanged corpus fingerprint. The uploaded existing `conference_v103_r1` frozen configuration produces the same scientific compatibility key and judge-configuration digest as its original combined report and held-out report. Tests verify preserved historical manifests, collection of existing Gemini jobs, synchronous dispatch and correct standard/batch pricing, and read-only model-filtered reporting. No live API requests or native Windows execution were performed. The update contains replacement source, tests and documentation only; no experimental data, model settings, prompts, journals, reports, credentials or approvals are included or rewritten. The software source-code hash is provenance only, not a resume gate. Existing request identifiers, corpus/plan consistency checks and judge approval remain intact. Report mixed Gemini transport as actually observed in the response records.
