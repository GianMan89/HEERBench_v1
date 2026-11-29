# Manuscript method text

## Corpus and task construction

HEERBench combines ten scenarios adapted from MA-Bench with an English adaptation
of the historical German Army exercise *Verteidigung 92/93*. The corpus contains
522 questions, comprising 189 Identify, 158 Assess and 175 Conclude tasks, organised
into 159 complete chains. Each question belongs to a complete chain, and shared
questions retain a single identity. MA-Bench's original reasoning tiers remain
separate provenance metadata. Its 1,257-item ledger records 849 retained items and
408 exclusions, while the German prototype has a separate conversion ledger.

The ABF categories describe the function of an observable answer. Identify retrieves
supplied information, Assess establishes its significance, and Conclude derives a
concrete consequence. Consequences include tasks, requirements, options to pursue
or exclude, and specific information or verification requirements linked to a
decision. Generic uncertainty alone is insufficient. Each task has a source-linked
reference, atomic positive criteria and separate material-error checks. The German
Taktikzentrum solution is authoritative; translation and decomposition preserve its
military determinations. Different substantive solutions are not substituted as
acceptable alternatives. Original source scans and aligned translations permit
inspection of this policy.

## Experimental design

Each target model answers the same questions under three conditions. E1 elicits
independent responses from the complete scenario packet. E2 additionally supplies
versioned reference answers for the question's direct parents. E3 supplies the same
model's actual parent answers from the same repetition. All conjunctive parents are
provided, and each request starts in a fresh context. A tasks are generated once
and reused at the beginning of E3. The packet remains available in every condition.
The design requires 1,188 generation requests per model and repetition. The planned
main evaluation uses three repetitions, with incrementally selectable default and
frontier model pools. A separate pilot selects two complete chains per scenario
and one repetition with two models, giving 388 generation requests.

## Scoring and analysis

A blinded GPT-6 Luna primary judge evaluates required criteria and applicable errors
using the reference and complete source context. Luna uses medium reasoning effort and a 16,384-token output cap, including reasoning, in a separate judge profile. Secondary scoring is disabled in the default protocol.
Complete scenario documents form a stable cacheable prefix, with answer-specific
material following it. Cache hits and writes are measured from provider usage. Protocol validation checks completeness and answer evidence IDs; supporting original
lines are extracted deterministically by the harness, not copied by the judge. At most three total attempts are allowed for invalid judge
responses, and the first valid judgement is retained regardless of score. All
attempts are logged. Judge preparation uses sixty model answers, partitioned into
ten development and fifty held-out answers by connected component. One military
expert supplies the human reference labels once; the primary judge is compared against the sixty answers. Achieved agreement, coverage and
class-specific error detection must be reported; inter-human agreement is not
claimed. The absence of a second judge limits assessment of judge-specific bias. Luna is also a tested target; possible self-preference must be disclosed.

Question and chain success are reported alongside material-error incidence and
execution/scoring coverage. Paired E2–E3 and E3–E1 contrasts use the same question,
model and repetition. Aggregation gives stages and scenarios equal weight.
Combined, MA-only and German-only summaries are retained. The German subset is one
case and receives no scenario-cluster confidence interval. E2–E3 varies completeness,
phrasing and salience as well as parent correctness, so it is not interpreted as a
pure causal effect of one error. Incorrect-parent/incorrect-child associations
require a separate content-level attribution before being called error propagation.

## Status of this text

These paragraphs describe the implemented protocol and intended experiment.
Replace planned-experiment wording only after collection. Actual models, returned
versions, collection dates, costs, completed repetitions, validation statistics and
results must come from the frozen run reports. No such results are supplied by this
repository release. See `protocol.md`, `judging.md` and `metrics.md` for full details.
