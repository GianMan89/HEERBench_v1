# Dataset dictionary

The canonical dataset separates model-visible scenario information from evaluator references and source provenance. Counts are derived from the records. The original MA-Bench item count, constructed question count, criterion count and chain count are different quantities.

The source-corpus values are `ma_bench` and `deu_htw9293`. Model-visible files never contain the scoring records.

## Common identifiers and source policy

| Field | Meaning |
|---|---|
| `case_id` | Stable scenario identifier. C1–C10 identify MA-derived scenarios and C11 identifies the German scenario. |
| `source_corpus` | Source family, values `ma_bench` or `deu_htw9293`. It records provenance rather than model input or a national experimental treatment. |
| `question_id` | Unique stable node ID, for example `HB-C11-A001`. Reuse the ID across chain memberships. |
| `abf_stage` | Response function, one of A, B or F. It is separate from the original MA-Bench reasoning tier. |
| `reference_policy` | Interpretation of the expected answer and acceptable alternatives. The values below distinguish the two source policies. |
| `source_role` | The role of a source asset, independently of whether it is included in model input. |
| `model_visible` | Whether the asset is part of the frozen scenario packet supplied to target models. |
| `annotation_status` | Actual review state of the adaptation or translation. It must not be inferred from source authority or publication permission. |

The `reference_policy` semantics are as follows.

- **`criterion_based_exemplar`** applies to MA-derived constructed references. The expected answer exemplifies the rubric. A different supported formulation is acceptable when it satisfies the criteria, preserves required qualifications and does not trigger an applicable material error.
- **`authoritative_solution`** applies to C11. The cited Taktikzentrum solution determines the substantive military reference. Translation and decomposition preserve that result. Semantically equivalent formulations are acceptable; competing substantive solutions are not added as alternatives to the authoritative result.

C11 document records use `source_role` values `model_visible` and
`authoritative_reference`. The original PDF registry separately records
`authority_role` as original scenario or absolute military ground truth. The
historical ABF teaching reference is cited in the method but not distributed in full. The default for inherited MA document records is visible.
`source_refs[].scope` and normalized source-link scope distinguish ordinary
`reference_excerpt` passages from evaluator-only `authoritative_reference` passages.
At scoring time complete visible documents use `complete_scenario_document` scope.
A factual adaptation can be visible when its content and measurement boundary are
explicitly documented. None of these metadata makes generated parent answers
implicitly authoritative.

## Question records

`reference/questions.jsonl` contains one record per unique question.

| Field | Meaning |
|---|---|
| `title` | Human-readable description of the task. |
| `question` | Neutral English question used unchanged across E1, E2 and E3. |
| `expected_answer` | Self-contained reference text. This exact versioned text is supplied as a parent answer in E2. |
| `criteria` | Required independently assessable propositions, each with a stable `criterion_id`, `text` and `required` flag. |
| `acceptable_alternatives` | Permitted equivalent formulations or solution variants consistent with `reference_policy`. |
| `error_conditions` | Question-specific material errors, separate from missing positive content. |
| `source_refs` | Links to visible premises and, for C11, evaluator-only authoritative passages, distinguished by scope; document IDs and one-based inclusive line locators are preserved. |
| `source_fidelity_error_id` | Identifier of the common check for material unsupported or contradictory factual assertions. |
| `chain_ids` | Complete chains containing the question. This does not multiply experimental requests. |
| `origin` | Whether the question is directly adapted, consolidated, decomposed or newly constructed as a required companion. |
| `source_item_uids` | Original items directly represented by scored requirements. It must not include an item merely used as historical inspiration. |
| `lineage_item_uids` | Additional retained construction lineage, distinguished from directly scored coverage. |
| `original_tiers_by_item` | Unchanged MA-Bench reasoning tiers keyed by original item. Not applicable to German-origin questions. |
| `original_adaptation_cases_by_item` | Original MA conversion categories, preserved independently from the resulting ABF function. |
| `original_item_ids` | German pilot task identifiers represented by the adapted question, where applicable. |
| `derivation_note` | Brief explanation of the transformation or why a constructed companion is necessary. |

If a field is not applicable, use the schema's explicit empty or null representation. Do not fabricate MA-Bench item IDs, tiers or severity for C11. Original pilot questions that are excluded remain in the conversion ledger rather than as unlinked benchmark nodes.

## Documents and source links

Each scenario packet contains its complete fixed model-visible source set. Document records retain `case_id`, `doc_order`, `title`, `text`, source family and original-source identity. A `doc_id` such as `C11:D01` identifies packet order, not a PDF's original numbering.

Source-link records connect a question to an exact excerpt through `source_link_id`, `doc_id`, `line_start`, `line_end` and `source_excerpt`. German provenance additionally records the original file, PDF page, relevant printed locator, German passage and aligned English translation or adaptation. Original spelling, time references and scan markings remain recoverable. An English annotation is not described as expert-approved unless that review occurred.

Keep user-attested publication permission separate from source authority, translation review, task review and judge approval. None of those states implies the others.

## Dependencies and chains

`reference/dependencies.jsonl` identifies `child_id`, `parent_ids`, `logic`, `rationale` and the qualitative `counterfactual_test`. `logic: ALL` means the parents jointly support the child. The current implementation allows one fixed parent set per B/F child. A and B parents can jointly support an F task when each has a necessary role.

`reference/chains.jsonl` identifies `chain_id`, `case_id`, `a_ids`, `b_ids`, `f_ids`, dependencies and a chain rationale. Each chain contains at least one node of each stage and every required parent of its members. Questions can be shared by several chains. A chain membership is an analysis relationship, not an independently sampled question.

## Error checks and item accounting

Inherited MA-Bench error records contain an original negative item ID, `question_id`, observable `trigger`, applicability explanation and `error_link_id`. Original negative wording is retained for provenance. The trigger defines error presence; it is not a desired response.

Local error records contain `local_error_id`, `question_id`, `text`, `origin` and `category`. German error checks are locally authored operationalisations of the authoritative solution and must not be labelled inherited MA-Bench items. The common source-fidelity category permits conditional proposals and justified derived assessments while rejecting invented scenario facts.

The final MA item ledger retains all 1,257 original items and a single final disposition with rationale, direct scored associations and omitted facets where coverage is partial. It records 849 retained and 408 excluded items. The German conversion ledger similarly accounts for original pilot tasks, supplementary controls and multiple-choice companions. Auxiliary formats and rotations do not inflate the primary free-response corpus.

## Experimental references

E1 has no parent outputs, E2 inserts versioned parent references, and E3 inserts the same model's actual parent answers from the same repetition. The neutral parent label is identical in E2 and E3. Gold-reference labels, solution annotations and reviewer comments are not placed in target prompts.

Dataset and protocol fingerprints bind records to the frozen run. The dataset fingerprint is computed from the loaded questions (including references and criteria), chains, dependencies, source links, error checks, source documents and model-visible packets. Repository documentation, original PDFs and publication metadata are not part of this fingerprint. Edits to experimental records require a new fingerprint and appropriately scoped experiment record.
