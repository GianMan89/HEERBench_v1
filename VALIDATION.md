# Release verification — HEERBench 1.0.0

Verification date: **2026-11-28**. The checks below were performed offline on
Linux with **Python 3.13.5**, pytest 9.0.2, NumPy 2.3.5, PyYAML 6.0.3,
httpx 0.28.1 and jsonschema 4.26.0. No paid model calls were made and no API
credentials were used. These are implementation checks, not experimental results.

## Results

| Check | Observed outcome |
|---|---|
| Full software suite | **326 passed and 11 subtests passed**, 64.74 seconds |
| Runtime corpus validation | Passed for all 522 questions, 159 chains and 333 dependency sets |
| Corpus identity and packaging | Documentation-only changes and removal of original PDF assets do not affect runtime validation or corpus identity; changed experimental reference answers change the fingerprint |
| Standard-library construction validation | Passed with `python -S`, including every original MA item and all source links |
| MA source preservation | Original ten-case, 112-document and 1,257-item raw subset matches the upstream release manifest |
| German original source preservation | Both distributed exercise PDFs match their recorded original byte sizes and SHA-256 hashes; the historical teaching manual is not distributed |
| English/reference boundaries | Four C11 documents visible to targets; 34 bilingual authoritative references confined to evaluation |
| Normalised scoring records | 2,389 positive criteria, 1,326 source links, 492 inherited and 1,218 local error links consistent |
| Full-corpus context preflight | All 25 distinct target profiles ready under saved context limits, all eleven scenarios and E1/E2/E3 |
| Fresh-pilot plan | 22 chains, 98 unique questions, 388 generation requests across two targets and one repetition |
| Pilot context preflight | Both pilot targets ready; no credential or live endpoint checks |
| Calibration sampling regression | Default completed-plan metadata supports 10 development and 50 held-out answers, with all 33 scenario-by-stage cells covered in held-out selection |
| Offline pipeline demonstration | Previously verified on the identical experimental content and unchanged execution pipeline: 95 mock generations and 95 deliberately unscorable mock judge records, with JSON/CSV/Markdown reports |
| Local documentation links | No unresolved relative Markdown links in the release guides and construction method |

The software suite includes graph closure, immutable plans, same-model/repetition
parent association, shared-node counting, source-fidelity scope, authoritative
C11 reference handling, three-total-attempt judge retries, exact quotation checks,
Windows-compatible locking, validation sampling, source-subset reporting and
credential-safe packaging.

`docs/verification/context_preflight.json` records the full-context check. It uses
reference-sized parent reservations; actual sequential responses are checked again
before dispatch. This offline result does not certify provider permissions,
account credits, tokenizer-exact billing or future model availability. Model and
price records are dated source snapshots.

## Reproduce

After installing the repository:

```text
python -m heerbench validate
python -S data/heerbench_v1/scripts/validate_dataset.py
python -m pytest -q
python -m heerbench demo --out runs/offline_demo
```

The GitHub Actions workflow runs offline validation on Windows and Ubuntu with
Python 3.13. That workflow is supplied, but those hosted jobs were not executed
in this session. Native Windows execution is therefore not asserted by the local
Linux test result. The repeated software checks used the local Python and pytest versions stated above, not a fresh installation of the pinned Windows environment.

The MA broad-F review is an AI-assisted construct audit. It is not a new independent
military review. C11 source authority and publication approval are recorded, while
English adaptation review, actual single-expert judge validation and live model
results remain separate empirical work. No completed expert worksheet, fabricated
judge agreement or target-model performance is bundled.
