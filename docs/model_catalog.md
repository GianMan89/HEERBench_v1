# Model catalogue and dated cost snapshot

The executable catalogue is [`configs/provider_catalog.yaml`](../configs/provider_catalog.yaml).
Its recorded `verified_on` date is **2026-11-28**. The tables below reproduce that
snapshot. They do not assert present account access, endpoint availability, or a
new public verification for this release. The saved endpoint responses are in
[`provider_sources/`](provider_sources/), including
[`native_verification.json`](provider_sources/native_verification.json). Each
profile retains its original provider source URLs and metadata date.

There are **25 distinct target profiles**. The `default` pool contains 11 models,
the optional `frontier` pool contains 15, and Gemma belongs to both. The `pilot`
selection contains `qwen35_9b` and `gemma4_31b`. Pool membership selects models to
run and does not change the experimental conditions. The three configurations
are [`main.yaml`](../configs/main.yaml), [`frontier.yaml`](../configs/frontier.yaml)
and [`pilot.yaml`](../configs/pilot.yaml).

Architecture and parameter counts are recorded provider metadata. `unknown` and
`Undisclosed` remain explicit. Architecture, training, serving precision and model
size vary together, so these profiles do not isolate the effect of architecture.
MoE denotes mixture of experts. Native API precision is undisclosed. A router
backend without a precision suffix has unknown precision in the catalogue.

## Default target pool

| Selector | API model and recorded source | Architecture | Total / active parameters, billions | Serving backend / precision | Input ceiling, tokens | Standard input / output, USD per million |
| --- | --- | --- | --- | --- | ---: | ---: |
| `gpt6_luna` | [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | Undisclosed | unknown / unknown | OpenAI | 1,050,000 | 0.1 / 0.5 |
| `claude_haiku55` | [claude-haiku-5-5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | Undisclosed | unknown / unknown | Anthropic | 1,000,000 | 0.1 / 0.5 |
| `gemini35_flash_lite` | [gemini-3.5-flash-lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) | Undisclosed | unknown / unknown | Google | 1,048,576 | 0.3 / 2.5 |
| `qwen35_9b` | [qwen/qwen3.5-9b](https://openrouter.ai/api/v1/models/qwen/qwen3.5-9b/endpoints) | Dense, hybrid attention | 9 / 9 | primeintellect/bf16 | 262,144 | 0.085 / 0.125 |
| `qwen36_27b` | [qwen/qwen3.6-27b](https://openrouter.ai/api/v1/models/qwen/qwen3.6-27b/endpoints) | Dense, hybrid attention | 27 / 27 | chutes/fp8 | 262,144 | 0.25 / 2 |
| `qwen36_35b_a3b` | [qwen/qwen3.6-35b-a3b](https://openrouter.ai/api/v1/models/qwen/qwen3.6-35b-a3b/endpoints) | MoE, hybrid attention | 35 / 3 | coreweave/fp8 | 262,144 | 0.1 / 0.89 |
| `gemma4_31b` | [google/gemma-4-31b-it](https://openrouter.ai/api/v1/models/google/gemma-4-31b-it/endpoints) | Dense | 30.7 / 30.7 | coreweave/fp4 | 262,144 | 0.1 / 0.34 |
| `deepseek_v4_flash` | [deepseek/deepseek-v4-flash](https://openrouter.ai/api/v1/models/deepseek/deepseek-v4-flash/endpoints) | MoE | 284 / 13 | deepinfra/fp8 | 1,048,576 | 0.09 / 0.18 |
| `mistral_small4` | [mistralai/mistral-small-2603](https://openrouter.ai/api/v1/models/mistralai/mistral-small-2603/endpoints) | MoE | 119 / unknown | mistral/zdr | 262,144 | 0.15 / 0.6 |
| `llama4_maverick` | [meta-llama/llama-4-maverick](https://openrouter.ai/api/v1/models/meta-llama/llama-4-maverick/endpoints) | MoE | unknown / 17 | parasail/fp8 | 524,288 | 0.35 / 1 |
| `nemotron35_lightning` | [nvidia/nemotron-3.5-lightning](https://openrouter.ai/api/v1/models/nvidia/nemotron-3.5-lightning/endpoints) | MoE | 30 / 3 | deepinfra/bf16 | 262,144 | 0.06 / 0.16 |

## Optional frontier pool

These profiles are prepared for explicit selection before a run. They are not
submitted automatically when the default configuration is selected.

| Selector | API model and recorded source | Architecture | Total / active parameters, billions | Serving backend / precision | Input ceiling, tokens | Standard input / output, USD per million |
| --- | --- | --- | --- | --- | ---: | ---: |
| `muse_spark13` | [meta/muse-spark-1.3](https://openrouter.ai/api/v1/models/meta/muse-spark-1.3/endpoints) | Undisclosed | unknown / unknown | meta | 1,048,576 | 1.25 / 4.25 |
| `claude_opus5` | [claude-opus-5](https://platform.claude.com/docs/en/models/opus-5/overview) | Undisclosed | unknown / unknown | Anthropic | 1,000,000 | 5 / 25 |
| `glm53` | [z-ai/glm-5.3](https://openrouter.ai/api/v1/models/z-ai/glm-5.3/endpoints) | Undisclosed | unknown / unknown | z-ai/fp8 | 1,048,576 | 1.4 / 4.4 |
| `gpt6_astra` | [gpt-6-astra](https://developers.openai.com/api/docs/models/gpt-6-astra) | Undisclosed | unknown / unknown | OpenAI | 1,050,000 | 10 / 50 |
| `kimi_k3` | [moonshotai/kimi-k3](https://openrouter.ai/api/v1/models/moonshotai/kimi-k3/endpoints) | Undisclosed | 2800 / unknown | moonshotai | 1,048,576 | 3 / 15 |
| `gpt56_sol` | [gpt-5.6-sol](https://developers.openai.com/api/docs/models/gpt-5.6-sol) | Undisclosed | unknown / unknown | OpenAI | 1,050,000 | 4 / 20 |
| `gpt56_luna` | [gpt-5.6-luna](https://developers.openai.com/api/docs/models/gpt-5.6-luna) | Undisclosed | unknown / unknown | OpenAI | 1,050,000 | 0.2 / 1.2 |
| `nemotron3_ultra` | [nvidia/nemotron-3-ultra-550b-a55b](https://openrouter.ai/api/v1/models/nvidia/nemotron-3-ultra-550b-a55b/endpoints) | MoE, Transformer/Mamba | 550 / 55 | coreweave/bf16 | 262,144 | 0.5 / 2.15 |
| `minimax_m3` | [minimax/minimax-m3](https://openrouter.ai/api/v1/models/minimax/minimax-m3/endpoints) | Undisclosed | unknown / unknown | deepinfra/fp8 | 524,288 | 0.28 / 1.1 |
| `claude_fable51` | [claude-fable-5-1](https://platform.claude.com/docs/en/models/fable-5-1/overview) | Undisclosed | unknown / unknown | Anthropic | 1,000,000 | 10 / 50 |
| `qwen38_max` | [qwen/qwen3.8-max-0902](https://openrouter.ai/api/v1/models/qwen/qwen3.8-max/endpoints) | MoE | 2400 / unknown | alibaba | 983,616 | 2 / 6 |
| `deepseek_v4_pro` | [deepseek/deepseek-v4-pro](https://openrouter.ai/api/v1/models/deepseek/deepseek-v4-pro/endpoints) | MoE | 1600 / 49 | siliconflow/fp8 | 1,048,576 | 0.9 / 1.7 |
| `gemini31_pro` | [gemini-3.1-pro-preview](https://aistudio.google.com/docs/models/gemini-3.1-pro-preview) | Undisclosed | unknown / unknown | Google | 1,048,576 | 2 / 12 |
| `mistral_medium35` | [mistralai/mistral-medium-3-5](https://openrouter.ai/api/v1/models/mistralai/mistral-medium-3-5/endpoints) | Dense | 128 / 128 | mistral/zdr | 262,144 | 1.5 / 7.5 |
| `gemma4_31b` | [google/gemma-4-31b-it](https://openrouter.ai/api/v1/models/google/gemma-4-31b-it/endpoints) | Dense | 30.7 / 30.7 | coreweave/fp4 | 262,144 | 0.1 / 0.34 |

## Judge profiles

The primary judge scores all eligible responses. The secondary judge scores the
fixed 20% sample described in [`judging.md`](judging.md). Neither profile is
implicitly added as a target model. Both underlying models are already present
in the default target pool, so disclose potential model-family self-preference.
The judge profiles use **high effort**, with explicit **30m** caching for Luna and
**1h** caching for Haiku. Their target profiles retain medium effort and the
original target cache settings. Exact `_judge` IDs select the judge profiles;
bare API model names continue to select the target profiles.

| Selector | API model and recorded source | Architecture | Total / active parameters, billions | Serving backend / precision | Input ceiling, tokens | Standard input / output, USD per million |
| --- | --- | --- | --- | --- | ---: | ---: |
| `gpt6_luna_judge` | [gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | Undisclosed | unknown / unknown | OpenAI | 1,050,000 | 0.1 / 0.5 |
| `claude_haiku55_judge` | [claude-haiku-5-5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) | Undisclosed | unknown / unknown | Anthropic | 1,000,000 | 0.1 / 0.5 |

## Interpreting capacities, prices and availability

The input ceiling is a provider limit, not the size of a scenario that is guaranteed
to fit. Admission checks include instructions, the full model-visible scenario,
the question, required parent responses and the reserved output. `preflight` is
offline and does not test account access. Each actual request is checked again,
which matters when generated parent responses exceed their reference lengths.
No source or parent is silently truncated.

Prices above are **standard, uncached, lowest-context-tier rates from the
2026-11-28 snapshot**, before taxes or other account charges. The full catalogue
separates native batch rates, cache reads, cache writes and context tiers. In
particular, Haiku 5.5 changes tiers above 100,000 input tokens, the listed OpenAI
profiles above 272,000, and Gemini 3.1 Pro above 200,000. The GPT-5.6 Sol saved
promotional card expires on **2026-11-30**. An expired card yields an incomplete
cost estimate until refreshed. Actual expenditure must be reconciled with the
provider invoice. See [`providers.md`](providers.md) for accounting details.

Hosted weight revisions are unknown or provider managed in these profiles.
OpenRouter routes are pinned to one backend, with fallback disabled and known
precision constrained where available. Returned model identities must match the
frozen allowlist. The GPT-5.6 Luna record specifically notes account-dependent
access. Gemini 3.1 Pro uses a preview identifier. Verify access, returned versions,
usage fields and response handling in a small pilot before a large collection.
A catalogue entry alone establishes none of those account-specific properties.

## Select a model without changing earlier observations

```powershell
heerbench models --group default
heerbench models --group frontier
heerbench run --study conference_v1 --config configs/main.yaml --models qwen35_9b --repetitions 3 --plan-only
heerbench run --study conference_v1 --config configs/frontier.yaml --models gpt6_astra --repetitions 3 --plan-only
```

These planning commands make no API calls. Select only the models intended for
the next collection. The main and frontier configurations use the same protocol,
so their observations can share `conference_v1`. Repetitions are desired totals
per selected model. See [`incremental_reporting.md`](incremental_reporting.md)
for execution, resumption and consolidation.
