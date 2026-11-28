# Release verification for v0.4.2

The bundled benchmark v0.6.1 and software v0.4.2 were checked offline on Linux (Python 3.13). No paid model calls were made.

## Verified

- The complete automated suite passed: 309 tests and 11 subtests, including a regression test that rejects calibration pooling across distinct dataset fingerprints.
- The structural validator reports no errors for 1,257 original rubric items, 112 documents, 488 questions, 2,242 positive criteria, 150 chains, 313 dependency sets, 1,232 source links and 492 inherited error links.
- The final ledger contains 735 retained positive items and 114 retained negative checks, with 408 original items excluded. Excluded items have no final question, chain or lineage associations.
- All 39 bundled corpus files are unchanged from the consolidated benchmark release.
- Fresh pilot planning creates 336 generation requests for 84 unique questions and 20 chains with the two default pilot models. Ordinary incremental execution and same-dataset calibration pooling remain covered by the automated tests.

## Limits

These are software and structural checks, not empirical model results, independent military validation or judge approval. Native Windows execution and live provider account access were not tested in this release.

## Reproduce

Install the optional test dependencies with `python -m pip install -e ".[test]"` and execute `python scripts/validate_release.py`. See `docs/PILOT_WINDOWS.md` for installation and the fresh pilot workflow.
