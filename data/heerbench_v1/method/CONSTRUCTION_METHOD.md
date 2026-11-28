# Construction and evaluation method

## Scope and corpus

HEERBench evaluates observable analytical outputs for military command and staff decision support. The corpus combines ten scenarios adapted from MA-Bench with an English adaptation of the historical German Army training scenario *Verteidigung 92/93*. It measures bounded document-based tasks and their dependencies. It does not measure operational effectiveness, human–AI team performance or the internal reasoning process of a model.

The unchanged MA-Bench subset originates from 1,257 rubric items and 112 model-visible documents. Its final inclusion ledger retains 849 original items, comprising 735 positive requirements and 114 negative error checks, and excludes 408. The retained material supports 488 unique questions and 150 complete chains. A partially covered original item is counted once and its omitted facets are documented. The number of original items is therefore distinct from the number of constructed questions, criteria or chain memberships.

The German subset has **34** questions and **9** chains. The combined release has **522** questions and **159** chains across eleven scenarios. These counts are derived from the final records and checked by the validators. The original German pilot tasks and their final conversion dispositions are separately traceable.

## ABF operationalisation

The task functions are motivated by *Ansprechen–Beurteilen–Folgern* (ABF). The supplied historical *Unterrichtsmappe zum Ausbildungsgebiet Führung im Gefecht — Taktik*, PDF page 106, printed A 3 III 1-2, describes identifying information, assessing its significance for own action and deriving necessary or possible action. It also recognises priority investigations and excluded options as possible conclusions. This document is a historical teaching source, not a claim about the current edition of Bundeswehr doctrine.

- **A — Identify** retrieves relevant supplied information while preserving its status as a fact, report, assumption, order or existing assessment. Retrieving an action already ordered is an A task.
- **B — Assess** establishes the significance of that information for a bounded problem, such as a mismatch, implication, trade-off, dependency or risk. Reproducing a supplied assessment alone does not establish a new B inference.
- **F — Conclude** derives a concrete consequence for planning or action. Valid consequences include tasks, resource or coordination requirements, changes to plans, decision prerequisites, options to pursue or exclude, and specific information or verification requirements tied to a decision. Repetition of an assessment or generic uncertainty is insufficient. A physical action is not required in every case.

The 166 existing MA-derived F tasks were reviewed against this broader interpretation and retained unchanged. Their concentration on staff support, readiness, resources and decision prerequisites remains a scope limitation. The task categories are observable response functions and do not describe mandatory internal cognitive stages.

## Construction of questions and references

MA-Bench items are converted according to four adaptation cases. Explicitly stated information produces an A task. An assessment requirement can produce a B task with separately constructed A companions. A derived task or requirement can produce an F task with preceding A/B questions. A compound requirement is decomposed into independently assessable functions. No rule expands every original item into a triplet.

Original extraction, synthesis and inference tiers remain separate MA-Bench metadata. They describe the source rubric's reasoning demands and are not recoded as A, B or F. Several original items may support one question, one compound item may support several questions, and a newly constructed companion can have no directly scored original item. Direct coverage and construction lineage are distinguished.

Every question has neutral wording, a self-contained expected answer, atomic positive criteria, applicable alternatives, error conditions and source locators. The question does not disclose its reference answer or scoring conditions and remains interpretable without a preceding response. A relational requirement remains one criterion where the relationship is the proposition being assessed. Independently satisfiable facts or requirements are separated. There is no fixed four-criterion rule.

A required criterion is satisfied only when its substantive content and necessary qualifications are present without a material contradiction. Local errors and applicable inherited MA-Bench negative checks are scored separately from omissions. A proposed consequence is not unsupported merely because it does not appear verbatim in a source. Invented facts, allocations or approvals remain errors. The original MA-Bench severity weights are preserved as provenance and do not define a new weighted aggregate.

Each scenario has one fixed model-visible packet. Reference answers, rubrics and complete solutions remain evaluator material. Question construction checks that all required premises are available to the tested model. A hidden solution is not used to supply facts absent from the scenario. Factual premises transcribed from a solution or map-derived analysis are explicitly identified as authored source adaptations, and are checked so that they do not disclose an inference being tested by another question.

## German scenario and authoritative reference policy

For the German scenario, the Taktikzentrum solution is the authoritative reference specified by the contributing military authors. The adaptation preserves its military determinations. Translation, question decomposition and criterion formulation expose those determinations for evaluation without replacing them with another tactical solution. Semantically equivalent English formulations are acceptable; a different substantive military answer does not become acceptable merely because it appears plausible.

German source locators, original task IDs, English source passages and reference translations remain linked. The provenance distinguishes original situation/order information, factual source adaptations, doctrinal construction references and withheld solution material. The final conversion ledger records retained, combined and excluded original pilot tasks. Exclusion of an unsuitable measurement item is separate from alteration of the authoritative solution.

The project owner has confirmed publication permission for the historical documents. Original scan markings are preserved as source features and do not create an additional release barrier in this repository. This user-attested permission is recorded separately from validation status. It does not constitute expert approval of newly generated English translations, question wording, criteria or dependency annotations. Those adaptations require their own military review before empirical validity is asserted.

## Dependencies and corpus consolidation

A dependency identifies a child question and the complete set of jointly relevant parent questions, with a rationale and a qualitative check of what premise change would alter the downstream justification. Shared topic or matching question numbers do not establish a dependency. The qualitative check is an annotation, not a performed causal-intervention experiment.

Each retained question belongs to at least one complete A–B–F chain. Questions can occur in several chains, and a child can require several parents. The current implementation uses one fixed parent set per child. A chain contains every jointly required parent of its included questions. Shared questions are evaluated once per model, repetition and condition; additional chain memberships do not create new observations.

The final MA-Bench item ledger is the authoritative 1,257-row account of inclusion, exclusion and scored coverage. Earlier screening snapshots are unnecessary for reproducing the released dataset. Generic validation checks identifiers, source links, criterion completeness, stage direction, parent closure and complete-chain membership. MA-Bench source integrity and original-item accounting are checked within that source subset rather than imposed on German-origin records.

## Common experimental protocol

RQ1 compares independently elicited task performance. RQ2 examines changes associated with explicitly supplied preceding analytical outputs while the original scenario remains available. The present study does not include source-degradation experiments or reasoning-mode ablations.

| Condition | Current question and packet | Supplied direct-parent outputs |
|---|---|---|
| E1 — Independent | Unchanged | None |
| E2 — Reference supported | Unchanged | Versioned expected answers |
| E3 — Sequential | Unchanged | Same model's generated answers from the same repetition |

Each request starts in a fresh context. Parent labels do not reveal whether an answer is a reference or a model output. Preceding outputs can be checked against the original packet. Only defined direct parents are supplied, not an accumulating conversation. A answers are generated once under E1 and reused as E3 starting outputs. An upstream API failure blocks the dependent call rather than being replaced by a blank or reference answer.

The main experiment uses three complete repetitions and the pilot one. The pilot selects complete chains from all eleven scenarios. The default and extended model panels use the same conditions and can be run incrementally by model. Provider versions, sampling settings, budgets, prompts, raw outputs, parent links, usage and failures are recorded. Successful target answers are not regenerated because they are poor. Separate assistance conditions from the German prototype and its multiple-choice companions are outside the primary free-response experiment.

For one model and repetition, generation requires N_A + 3(N_B + N_F) calls over the selected unique nodes. E2–E3 changes correctness together with completeness, phrasing and salience of preceding answers. It is not a pure causal estimate of one upstream error. A downstream failure after an upstream error requires a content-level link before it is described as propagated error.

## Judging, analysis and validation status

The frozen primary judge receives one candidate, its question, reference, criteria, applicable error checks, full model-visible source context and any task-scoped authoritative reference, without target-model or condition identifiers. It returns criterion-level structured verdicts with supporting quotations. Deterministic checks validate IDs, completeness and quotations; technical validity does not establish military correctness. Invalid judge responses have at most three total attempts under the common retry policy. The first protocol-valid judgement is retained regardless of its score. Retry attempts are logged and are not independent repetitions.

Judge preparation uses a preselected 60-answer panel with ten development answers and fifty held-out answers. Connected question groups remain within one partition. One military expert supplies or adjudicates the reference labels before inspecting automated verdicts. AI-assisted drafts, if used, must be disclosed. No inter-human agreement or independent expert consensus is claimed. The panel must include German-scenario answers. Prompt development uses only the development partition; held-out agreement, coverage and error-detection behaviour are then reported without implying that a small panel proves universal reliability.

A second judge from another model family scores a reproducibly selected 20% sample within each target-model/repetition group. Its results provide sensitivity analysis and do not replace expert reference labels. The same scoring policy applies to both source groups.

Report criterion completion, complete-question success, applicable errors and A/B/F results separately. Pair conditions for the same question, model and repetition. The primary B/F aggregate gives stages and scenarios equal weight. Retain per-scenario and source-subset results alongside the combined result. Chain scores preserve the shared-node structure; criteria and overlapping chain memberships are not independent samples. Uncertainty estimation resamples scenario and repetition blocks as specified by the executable analysis.

The MA construction and screening underwent the joint expert review reported by the project owner. This release does not invent annotation counts, independence, agreement statistics, C11 translation approval, judge validation or completed model results. Structural tests establish implementation consistency. One German-origin scenario does not permit a controlled national-doctrine comparison, and translating it into English does not create a multilingual evaluation.
