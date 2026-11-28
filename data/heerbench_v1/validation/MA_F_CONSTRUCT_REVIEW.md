# Folgern construct review of the MA-Bench adaptation

## Decision

Retain all **166** MA-derived F questions, expected answers and assessment criteria unchanged. The broader interpretation of *Folgern* does not require rewriting them. Each retained task already asks for a concrete consequence for staff work, rather than an unsupported summary or a generic statement of uncertainty.

This was an AI-assisted editorial review of construct fit. It does not constitute additional independent military-expert validation, a renewed source-accuracy audit of the complete MA-Bench corpus, or empirical validation of an automated judge.

## Basis and operational definition

The supplied historical *Unterrichtsmappe zum Ausbildungsgebiet Führung im Gefecht — Taktik*, PDF page 106, printed page A 3 III 1-2, defines *Folgern* in terms of effects on own intent and the identification of necessary or possible action. Its examples include priority questions to investigate, narrowing subsequent assessment, excluding options and possibilities for own conduct.

The common HEERBench definition can therefore read as follows.

> Folgern / Conclude derives a concrete consequence for subsequent planning or action from the assessed significance of the available information. Valid consequences include tasks, resource or coordination requirements, changes to plans or schedules, decision prerequisites, options to pursue or exclude, and specific information or verification requirements tied to a decision. Merely repeating the assessment or stating that information is uncertain is insufficient. A physical action is not required in every case.

This clarifies the accepted definition without changing the benchmark's scope. The absence of an RQ3 experiment with degraded information does not exclude ordinary F tasks that derive a decision-relevant information requirement from the supplied scenario.

## Review coverage

All 166 F prompts, reference answers and 762 positive criteria were reviewed, together with 229 inherited error links and 390 local error links. The latter include one source-fidelity check per F question. The inherited links represent 110 distinct source-item/trigger combinations, not 229 independent military requirements.

The item-level decisions are in `ma_f_construct_audit.csv`. Principal consequence families describe the emphasis of each task and are not new scoring categories. Many tasks contain more than one kind of consequence.

| Principal consequence family | Questions |
|---|---:|
| Information or verification requirement | 46 |
| Resource or support preparation | 39 |
| Coordination or handover requirement | 28 |
| Decision condition or prerequisite | 16 |
| Specification of assessment or option-comparison criteria | 16 |
| Scheduling or contingency preparation | 12 |
| Plan correction or revision | 9 |
| **Total** | **166** |

## Borderline functions checked

Information tasks specify what to obtain and how the result affects a decision. For example, HB-C2-F011 requests current partner-readiness fields, their origin, time and corroboration before adviser commitment. HB-C7-F026 connects location verification to support resources and timing. Neither is satisfied by saying that information is incomplete.

Assessment-specification tasks require a concrete change to the decision process or planning product. HB-C4-F015 requires observable termination indicators and verification responsibility. HB-C9-F007 requires an obtainable outcome-linked measurement plan and referral of unresolved assessability. These tasks derive what the staff must establish next; they do not merely ask for the present situation to be assessed again.

Existing error checks constrain unsupported assertions, resource commitments or authority claims. They do not impose a rule that every F answer must order an immediate physical action. The common source-fidelity check explicitly permits conditional proposals, defensible derived assessments and requests to verify missing information. No error-check change is needed for the broader F definition.

## Scope of interpretation

The MA-derived subset places substantial emphasis on staff support, readiness, coordination, resources and decision prerequisites. Its satisfactory fit to the broader F definition does not demonstrate balanced coverage of every tactical or operational form of military conclusion. The paper should retain that scope limitation. The German scenario adds a different application context without retroactively changing what the existing questions measure.

No previously excluded original MA-Bench items were reinstated, and no chains were changed as part of this review. `ma_content_preservation.json` supplies the before/after scientific-field fingerprints for the assembled release. Whole-record baseline fingerprints in the audit summary predate metadata normalization and are not the canonical release file hash.
