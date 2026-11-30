# Release notes

## 1.0.1 evidence-ID correction (judge protocol 1.0.2)

- Replace judge-generated exact quotations with distinct IDs of numbered original nonblank answer lines. Preserve complete answer text and deterministically store original line text as evidence. Invalid IDs, missing required evidence, invalid source links and incomplete rubric coverage still fail validation.
- Retain the primary Luna medium-effort profile, 16,384-token cap, batch/cache settings, zero default secondary fraction and first-valid-response retry policy. Reuse the reviewed 60-answer panel in a fresh judge-only fork; do not copy old judgements or approvals. See `docs/JUDGE_RESTART.md`.

## 1.0.1 judge-budget correction

- Primary judge GPT-6 Luna now uses medium effort and an explicit 16,384-token output budget (including reasoning). Strict JSON, quotation validation, caching and retry policy are unchanged.
- Secondary sampling is disabled by default (fraction 0); the optional Haiku profile remains available for explicitly designed sensitivity checks. Pilot execution defaults to native batch for supported endpoints.
- `fork-judge --config` creates a new frozen calibration run from unchanged, completed target responses while applying updated judge and execution settings. It preserves the old journal and never copies old judgements or approvals. See `docs/JUDGE_RESTART.md`.

## 1.0.1

- Replaced the primary judge with GPT-6 Luna and the secondary judge with Claude Haiku 5.5, both at high effort. Separate judge profiles preserve the existing target-model settings and both target pools.
- Fixed judge prompt caching: complete scenario documents form a stable prefix, while question-specific material and the candidate answer follow the cache breakpoint. Full sources, authoritative references, exact quotation validation and the three-attempt limit are preserved.
- Grouped judge requests by scenario after sample selection. Configured 30-minute OpenAI and one-hour Anthropic judge caches; cache hits remain provider-controlled and are recorded from returned usage.
- Added optional secondary calibration on the same expert panel, with separate reports and no changes to primary approval or the main 20% secondary sample.
- Updated cost forecasts to use the actual judge request builder, include cache writes on misses and show calibration costs separately for each judge.
- Updated fresh-pilot instructions and offline verification. The complete dataset, generation prompts, scoring criteria and target-generation settings are unchanged from the public v1.0.0 archive.

## 1.0.0

- Unified eleven-scenario corpus with the ten MA-Bench adaptations and the English German Army training scenario.
- Authoritative Taktikzentrum reference policy, original-source preservation, bilingual provenance and complete ABF dependencies for C11.
- Broad Folgern definition including concrete information and verification requirements. The 166 MA-derived F questions were reviewed without substantive changes.
- Shared independent, reference-supported and sequential experiment protocol, two target-model pools and two judge profiles.
- Single-expert calibration with grouped development/held-out separation and exported scenario/stage coverage.
- Scenario and source-subset reporting, complete request/attempt logging, and at most three automatic judge attempts.
- Consolidated installation, protocol, dataset and reviewer documentation; credential-safe packaging and offline verification.
- The historical teaching manual is cited but not bundled. Experimental identity is computed from the loaded corpus; no repository-wide checksum inventories are required.

## In-place maintenance update

- Remove the software-hash resume gate. Preserve the original manifests, scientific configuration, plans, approvals and recorded results.
- Use synchronous Google/Gemini calls for all new requests. Collect existing Gemini batches with both provider state prefixes.
- Add `report --models` for individual-model reports; use the same CLI and study directories.
