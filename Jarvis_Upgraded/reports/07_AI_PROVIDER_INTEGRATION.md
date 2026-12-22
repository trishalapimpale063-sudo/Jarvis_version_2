# Provider integration and cost boundary

**IMPLEMENTED AND AUTOMATED TESTED** for policy routing, quota and simulated speech requests. **IMPLEMENTED AND LIVE VERIFIED** for account catalogue responses only. **BLOCKED** for live generative comparison and a verified OpenAI switch.

| Provider | Model-list probe | Duration |
|---|---|---:|
| Gemini | HTTP 200, 75 entries. 54 advertised generateContent and 12 advertised bidirectional generation | 853 ms |
| NVIDIA | HTTP 200, 33 entries | 717 ms |
| OpenAI | HTTP 401, credential rejected | 1,125 ms |
| DeepSeek | HTTP 401, credential rejected | 815 ms |
| Kimi | HTTP 401, credential rejected | 842 ms |
| Anthropic | No configured credential | No request |

[Account results](ultimate-20261221-1949/catalog.json) contain no prompts, response bodies or keys. A model list is not a credit check or capability benchmark. No paid generation was requested. The earlier zero-spend limit and absence of an accepted OpenAI credential precluded a comparable live benchmark. No provider switch was made. Application subscriptions do not establish API credit.

In Command settings → Models choose a provider, optionally enter a replacement key, and check its catalogue. Candidate models come from the account list. Method metadata and name filters narrow candidates but do not prove generation support. New validated credentials saved there use the existing Windows DPAPI vault. Existing file and environment keys remain intact. Existing setup paths and their storage were not bulk-migrated. A vault override takes precedence for that provider.

The shared router routes conversation, reasoning, tool use, vision, planning and summaries by task. An explicit capability pin constrains the provider and model. Legacy routing when left unchanged still has its existing priority and fallback behavior. Offline fallback can select local inference. Screen questions use a separate consent gate. PRIME's document scopes and model grants remain separate. No standalone embedding service was added to the lexical memory store.

The bar defaults to Windows speech. Optional [OpenAI transcription](https://developers.openai.com/api/docs/guides/speech-to-text/) and [speech output](https://developers.openai.com/api/docs/guides/text-to-speech/) use in-memory WAV. [Gemini audio](https://ai.google.dev/gemini-api/docs/audio) can be selected for final dictation. The continuous session still uses [Gemini Live](https://ai.google.dev/gemini-api/docs/live-guide). An OpenAI Live adapter is not implemented. Account discovery follows the [OpenAI catalogue](https://developers.openai.com/api/reference/resources/models/methods/list/), [Gemini models](https://ai.google.dev/api/models) and [Anthropic models](https://platform.claude.com/docs/en/api/models/list) references.

A daily SQLite counter reserves routed model attempts, speech calls and Live connections. A limit of zero blocks those requests. It does not meter every legacy connector, network retry or audio token. It is not a global dollar ceiling. No unverified pricing estimate is displayed. Existing PRIME limits still apply separately. Timeouts apply to routed calls, not the duration of Live sessions. [Policy tests](ultimate-20261221-1949/phase6.txt) cover provider isolation and competing reservations.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
