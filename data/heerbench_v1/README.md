# HEERBench dataset 1.0.0

The canonical release contains eleven scenarios, 522 questions and 159 complete
ABF chains. See `summary.json` for all denominators and source-subset counts.

- `model_input/packets/` and `model_input/questions.jsonl` contain target-model inputs.
- `reference/questions.jsonl` contains expected answers, criteria, alternatives,
  material errors, source references and complete-chain memberships.
- The other `reference/` tables normalise criteria, sources, dependencies, chains,
  memberships, inherited errors, local errors and the complete MA item ledger.
- `provenance/` preserves original MA items/documents and C11 original scans,
  source-aligned English adaptation, authoritative references and task disposition.
- `method/` describes construction, fields, accounting and actual review status.
- `validation/` records deterministic integrity checks and the MA construct audit.

Run `python data/heerbench_v1/scripts/validate_dataset.py` from the repository root.
This check uses the Python standard library. The normal experiment runner uses the
same canonical files and validates the frozen dataset before preparing requests.

The German solution is authoritative but not a target-model input. C11-specific
hidden references are permitted only for scoring and documented reference-parent
support under E2. Full solutions, criteria and reviewer comments are never supplied
to a target. The original scan labels remain unchanged; publication permission was
confirmed by the study owner on 2026-11-28.
