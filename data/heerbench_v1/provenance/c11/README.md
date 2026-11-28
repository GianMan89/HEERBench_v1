# C11 historical German training scenario

C11 adapts the Taktikzentrum des Heeres fictional exercise **Verteidigung 92/93** to the same English, open-response ABF-chain protocol as the ten MA-Bench-derived scenarios. It contains **34 questions, 9 complete chains and 20 fixed conjunctive parent sets**. The questions comprise **14 Identify, 11 Assess and 9 Conclude tasks**, with **147 required positive criteria** and **76 local error checks**, including one source-fidelity check per question. It introduces no MA-Bench rubric items or inherited MA-Bench negative-item counts.

## Authority and publication permission

The study owner explicitly confirmed publication permission for the two exercise PDFs and derived benchmark material on 28 November 2026. The historical Unterrichtsmappe is cited (including its ABF definition), but its complete PDF is not distributed and is not required for execution. The historical markings remain in the unchanged scanned source documents and do not impose a new workflow gate in this release. No declassification certificate or issuing-authority statement is fabricated by the repository.

The **Taktikzentrum Lösung is the authoritative military ground truth**. Its original German text is preserved. The English answer projections and atomic criteria express the selected parts of that solution; they do not replace its military decisions with alternative recommendations. Semantically equivalent wording is accepted. A different course of action is not accepted in place of an explicitly required authoritative conclusion. Literal extraction tasks additionally use the original order and situation to establish what was stated there.

The original military reference, preparation of an English benchmark adaptation, and validation of the automated judge are separate facts. The package does not claim an independently measured translation agreement or a completed live-model evaluation. Targeted review of the English adaptation and generated answers is part of the fresh pilot.

## Documents and information boundaries

| IDs | Role | Contents |
|---|---|---|
| C11:D01 | Model visible | English situation adaptation |
| C11:D02 | Model visible | English brigade-order adaptation |
| C11:D03 | Model visible | English reconnaissance adaptation |
| C11:D04 | Model visible | Explicit factual scenario cards and terminology |
| C11:D101–D134 | Evaluator only | German authoritative source passages with task-scoped English answer projections |

Every generation condition uses the same complete C11 packet. The source cards expose premises needed by the text-only adaptation, including terrain relationships and the dispositions being compared. The cards contain no scored preference or final own-action requirement. A stated specialist observation can itself be an A premise. For example, the existing reconnaissance judgement about the stream's obstacle value is not counted as a newly generated B assessment.

The model-visible packet does not contain the full solution, the reference keys, the prototype PRE files, the instructor directions on original L page 6, or the downstream battalion order in the solution. Judge-only documents and rubrics are not target-model inputs. The original maps are not evaluated. This is a text-based adaptation of the historical scenario.

The English order retains the substantive sections of the available eight-page textual excerpt. Place-name grid references, empty form fields, administrative exercise submission tasks and referenced graphic annexes are retained in the original-source archive rather than made into evaluation targets. The omitted coordinate information is not used to score any question. The source archive and `translation_alignment.csv` make the selection inspectable.

## ABF interpretation

The supplied U-Mappe, PDF page 106, defines Ansprechen as presenting/naming information, Beurteilen as assessing its significance and possible effects on own action, and Folgern as establishing effects on intent and identifying action needs or possibilities. It explicitly includes questions to investigate and excluded options. The benchmark therefore accepts a concrete information requirement as F when it identifies the missing information and the decision it enables. A generic statement of uncertainty is insufficient.

The nine chain endpoints illustrate concrete consequences: preparation priorities, choice between forward alternatives, ridge retention, timing of a passage closure, woodland flank protection, dismounted woodland defence, information needed for a later comparison, exclusion of an unsuitable village position, and use of supporting capabilities in depth.

## Prototype accounting

The colleague's prototype contained 20 core tasks, eight controls and six multiple-choice companions. **Eighteen core task IDs are represented in C11**. A07 is merged into the same intent extraction as A02. B02 becomes an A question because its central stream determination is already stated in the reconnaissance report. Missing A/B/F companions are constructed to make the dependency graph complete.

Two standalone extraction tasks are outside the primary corpus: A04 on communications restrictions and A06 on logistical priorities/timing. No complete authoritative solution-grounded chain was established for them. Their source information remains in the fixed packet and their original records remain in provenance. This is a chain-coverage exclusion, not a claim that their source facts are wrong.

The eight controls and six multiple-choice companions remain documented as auxiliary prototype material. They are not included in primary question, chain or criterion totals. Answer-position rotations are not independent tasks or scenarios. All 34 original prototype task IDs are accounted for in `prototype_item_disposition.csv`.

## Important solution-preservation decisions

1. **WEISSER STEIN.** Original solution R page 12 explicitly assigns company-strength forces to retention of the relevant woodland part. The prototype's prohibition on a precise force level is therefore not carried into the authoritative key. C11 accepts the original company-strength statement. The bounded F task scores the retention requirement and its purpose rather than a separate force-estimation exercise.
2. **Essential contribution.** R page 1 contains both establishing readiness after the long approach and stopping stronger first-echelon forces. C11 preserves both elements. It does not rewrite the reference as if preparation were irrelevant.
3. **Preparation frame.** The approximately twenty-hour frame from R page 1 is supplied explicitly in the scenario card. It is not recomputed from the original document's administrative times. No exact engineering-capacity prediction or invented work schedule is scored.
4. **Force table.** The original table on R page 19 is preserved unchanged. C11 supplies the original counts and assesses the qualitative imbalance and subsequent comparison limits. It does not ask for arithmetic reconciliation of the printed ratio entries.
5. **Spatial restriction.** The source documents retain their own wording. C11 assesses the ordered obligation to stop before the specified woodland line and does not ask the model to reconcile differences in enumerated woods or grid references between documents.
6. **Information requirement.** F007 is an explicit operationalisation of R page 19's finding that a concrete later numerical comparison cannot be made from the given quantities. Its information needs follow directly from the missing quantities; no different tactical solution is proposed.

## Common experimental protocol

E1 supplies the fixed scenario and question. E2 additionally supplies the authoritative expected answers of the defined direct parents. E3 supplies the same model's generated direct-parent answers from the same repetition. Parent labels are identical across E2/E3 and do not instruct the model to treat a possibly erroneous answer as binding. A answers are generated once and reused as E3 roots. Shared questions are not regenerated for each chain.

The prototype's S1–S4 support comparisons and A/B/C input modes are not extra factors in the primary experiment. The main study uses the same support policy, API runner, repetitions, judge protocol and logging as the other scenarios. Controls and multiple choice do not contribute to primary scores.

## Files for inspection

- `question_review.csv` gives every English question, expected answer, atomic criteria, error conditions, parents and chain memberships in one table.
- `prototype_item_disposition.csv` accounts for every original task.
- `translation_alignment.csv` and `source_card_alignment.csv` identify original pages and the scope of each English document or card.
- `authoritative_references.jsonl` links every question to its preserved bilingual evaluator document.
- `dependency_graph.mmd` records the entire directed graph.
- `original_prototype/` retains the source question/key and editorial records used for construction, not the colleague's parallel execution pipeline.
- `originals/` contains the two unchanged exercise PDFs (situation/order and authoritative solution). The teaching manual is not bundled.

All task/chain totals describe the fixed benchmark instrument. They are not additional independent military scenarios, human judgements or experimental repetitions.
