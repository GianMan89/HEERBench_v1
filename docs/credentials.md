# File-only API credentials

The supplied profiles read API keys exclusively from four local files.

| File | Used by |
| --- | --- |
| `secrets/openai.key` | OpenAI target models and the primary judge |
| `secrets/anthropic.key` | Anthropic target models and the secondary judge |
| `secrets/google.key` | Gemini target models |
| `secrets/openrouter.key` | Pinned OpenRouter target deployments, including both pilot models |

Paste the raw key alone on one line in each required file. Do not include quotes,
JSON, `API_KEY=`, or a byte-order mark. A trailing newline and Windows line endings
are accepted. Files for unused providers can remain empty. The configured
`api_key_file` selects the path relative to the repository root. No credential
environment variable is used as a fallback.

## Checks and logging

Listing models, planning, estimating and reporting do not read keys. The optional
credential preflight checks selected target key files without contacting the
provider. For an already planned pilot, run

```powershell
heerbench preflight --study pilot_v1 --credentials
```

This checks file readability and format. It does not check credit, quota, model
access or the judge accounts. Judge keys are read when their provider is called.
The provider reads a key immediately before an authenticated operation. Missing,
empty, malformed or unreadable files produce a diagnostic that identifies the
path without printing key contents.

Key locations may be recorded in configuration, but key values are never inserted
into prompts, request bodies, frozen manifests or reports. Authentication headers
are transient. Known key values and credential-named fields echoed by a provider
are redacted before logging. Raw provider records are otherwise retained.

## Git and release archives

The repository ignores `secrets/` contents except its README, as well as `*.key`,
`*.pem` and `.env` files. Blank key placeholders are for local setup. Keep live
credentials out of release ZIP archives and do not force-add them to Git. Ignore
rules do not remove credentials that were already committed. A published key
must be revoked and replaced.

A separately configured localhost service may explicitly permit unauthenticated
access. Remote endpoints cannot use that exception, and an invalid configured key
file is never bypassed. The supplied API profiles all use their configured files.
