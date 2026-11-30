# API execution, context and cost accounting

## Common information conditions

All eleven scenarios use the same API protocol. Every target request contains the
complete model-visible scenario packet, the neutral task question and the inputs
permitted by its condition. E1 supplies no parent answer, E2 supplies fixed parent
references, and E3 supplies the preceding generated answers from the same model
and repetition. There is no web search, retrieval library, external tool or hidden
scenario-specific assistance. C11 uses its English model-visible packet under the
same rules. Solution documents and scoring keys are judge inputs, apart from the
explicit parent references permitted in E2.

The adapters use HTTP through `httpx`. Each request records its model, instructions,
scenario prefix, variable task, output budget and configured inference parameters.
Provider-specific parameters cannot replace the prompt, selected model, tool
policy or candidate count. Each logical generation obtains one answer. Prefix
caching never reuses a completed answer across repetitions.

## Endpoints and capacity

[`provider_catalog.yaml`](../configs/provider_catalog.yaml) contains 25 distinct
target profiles in two optional selection pools and two judge profiles. Its
`verified_on` dates and stored endpoint responses describe the **2026-11-28
metadata snapshot**, not account access or a new verification. The exact API IDs,
backend pins, architecture metadata and dated prices are listed in
[`model_catalog.md`](model_catalog.md). Four local key files serve the selected
providers, as described in [`credentials.md`](credentials.md).

Returned model names must match the frozen `accepted_response_models` allowlist.
The default is exact matching to the requested model. OpenRouter uses one pinned
backend with fallback disabled and known precision constrained. An unexpected
model identity is recorded as a failure. A changed endpoint or allowlist requires
a new frozen configuration. A successful offline preflight does not establish
account access, credit, quota or a successful provider response.

Context admission includes instructions, the full packet, the question, all
required parents and the output allocation. The default local check estimates
from UTF-8 length with a framing allowance. A frozen local tokenizer can replace
that estimate when its file and hash are configured. Reference parent lengths
are used during preflight. The runner checks actual E3 parent text again before
submission. It never truncates sources or parents to make a request fit.

## Prefix caching and native batches

The stable scenario prefix precedes the question and parent answers. Comparable
requests preserve that prefix. Cache hits remain provider controlled and must be
reported from observed usage rather than assumed in the results.

| Adapter | Implemented cache handling | Native batch execution |
| --- | --- | --- |
| OpenAI Responses | Configured explicit prefix breakpoint or implicit mode, with separate read and lifetime-specific write accounting | Files upload and `/batches` for `/v1/responses` |
| Anthropic Messages | Explicit scenario-block breakpoint, with 5-minute or 1-hour TTL and separate read/write accounting | `/messages/batches` |
| Gemini | Implicit prefix caching, with cached tokens included in total prompt usage | Existing inline batches can be collected; new calls use standard transport |
| OpenAI-compatible chat through OpenRouter | Stable prefix order and reported cache usage | Standard requests only |

These are implemented adapter capabilities. Their provider references are retained
with the dated catalogue snapshot. See the recorded official documentation for
[OpenAI caching](https://developers.openai.com/api/docs/guides/prompt-caching)
and [batching](https://developers.openai.com/api/docs/guides/batch),
[Anthropic caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
and [batching](https://platform.claude.com/docs/en/build-with-claude/batch-processing),
and [Gemini caching](https://aistudio.google.com/docs/caching)
and [batching](https://aistudio.google.com/docs/batch-api).
No explicit Gemini cache-storage resources are created.

Judge requests use the same explicit cache support: complete scenario documents
form the prefix, with the question, answer, rubric and reference excerpts after
the breakpoint. GPT-6 Luna judges use `30m`; Claude Haiku 5.5 judges use `1h`.
Luna uses medium effort with a 16,384-token output budget; Haiku is optional and disabled by default. Judge profiles remain separate from target profiles. Both
synchronous and native-batch request builders carry the breakpoint. Judge
requests are grouped by scenario after secondary sample selection. Batch order,
concurrency and cache expiry can still cause misses; no hit rate is promised.

`main.yaml`, `frontier.yaml` and `pilot.yaml` use native batching for OpenAI and Anthropic when batch transport is selected. Google/Gemini and OpenRouter use standard execution and standard prices. Existing Gemini batches are still collected using their original handles, with either `JOB_STATE_*` or `BATCH_STATE_*` provider states. Batches contain only ready dependency nodes. Later E3 tasks
wait for their required generated parents. Native batch handles, request IDs and
collection results are retained. OpenAI and Anthropic results are matched by
custom IDs. Gemini uses returned keys or its ordered inline response only when
the result count matches exactly. Missing or duplicate results are visible errors.
A group of synchronous calls is never assigned a native batch discount.

## Responses, failures and retries

The response record retains final answer text, raw provider response, requested
and returned model identities, termination reason, normalized usage, payload hash,
execution mode and timing information. Provider-returned reasoning text remains
in the raw response and is not appended to the scored answer. Unreturned internal
reasoning is unavailable. Credentials are redacted at the logging boundary.

Target answers are retained even when incorrect, empty, refused or truncated.
Those outcomes do not trigger semantic retries. A failed upstream API call blocks
its dependent E3 requests because no preceding answer exists. The content score
of a successfully collected parent never gates generation of its descendants.

Malformed judge outputs receive **at most three total attempts**, including the
initial attempt. The request stays unchanged and the first protocol-valid output
is retained. A valid adverse or unscorable judgement is not retried. Every invalid
response and its available usage is preserved. These attempts are not additional
experimental repetitions. See [`judging.md`](judging.md) for the scoring contract.

Confirmed transient rejections may retry within the configured attempt bound.
A timeout or uncertain submission can conceal a completed paid request. Such
states require explicit recovery or adoption of a known provider batch instead
of blind resubmission. The event journal retains these decisions and errors.

## Estimates and observed charges

All rates are dated USD per million tokens. Standard and batch prices, cache
reads, cache writes and long-context tiers are applied separately from the frozen
card. No universal batch discount or assumed cache-hit rate is applied. The
catalogue records a **2026-11-30** expiry for the GPT-5.6 Sol promotional card.
Expired or incomplete rates cannot produce a complete cost estimate.

Offline forecasts use actual source packets and reference contracts. Unknown
candidate lengths are explicit output-token assumptions. The primary judge is
forecast for every planned answer. Secondary counts use the frozen sampling fraction, which defaults to zero. An optional forecast covers the primary 60-answer calibration panel, excluded from the main scoring total. A separate secondary calibration forecast is provided only when secondary sampling is enabled. All judge estimates use the live request builder and
assume zero cache hits, including prefix write charges on every miss. Forecasts make no paid calls and are superseded
by observed usage.

Cost calculations use decimal arithmetic. Billed reasoning is counted once within
output usage. Missing usage or rates remain unknown, including charges for failed
or uncertain submissions. Summing successful calls alone may understate spending.
The optional `max_cost_usd` cap bounds cumulative conservative reservations under
the supplied rate card, not unrelated account spending or provider invoices.

The recorded rate sources include [OpenAI](https://platform.openai.com/pricing),
[Anthropic](https://platform.claude.com/docs/en/about-claude/pricing),
[Google](https://ai.google.dev/gemini-api/docs/pricing) and each pinned OpenRouter
endpoint response in [`provider_sources/`](provider_sources/). Reconcile final
expenditure with provider invoices, including any taxes or non-token charges.
