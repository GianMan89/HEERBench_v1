# Source provenance

`rubric_items.jsonl`, the C1–C10 portions of `cases.jsonl` and `documents.jsonl`,
`MA_Bench_README.md` and `MA_Bench_MANIFEST.json` preserve the supplied MA-Bench
release. The validator compares original raw bytes for that subset against the
upstream manifest. Original rubric tiers, severity, polarity and wording are retained.

C11 records are appended under their own source family `deu_htw9293`. They do not
receive fabricated MA item IDs or reasoning tiers. `c11/README.md` explains the
native adaptation, exact source boundaries and authoritative solution policy.
`c11/source_registry.json` identifies the two distributed, unchanged exercise PDFs
and records the study owner's explicit publication approval. The historical
Unterrichtsmappe is cited for the ABF definition but its full PDF is not distributed. `c11/original_prototype/` retains
source tasks and keys without shipping a second execution framework.

Model-visible records are distinguished from evaluator-only authoritative records.
The full Taktikzentrum solution is a provenance asset. The teaching manual is a
bibliographic reference only; its full PDF is kept outside the repository. Only
the four declared English C11 input documents are included in the target packet.
