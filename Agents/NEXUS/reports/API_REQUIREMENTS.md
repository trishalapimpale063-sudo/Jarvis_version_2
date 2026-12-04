# API and model requirements

## Summary

NEXUS needs **no API key and no model** for its deterministic analyses (all calculations, constraint checks, sensitivity, scenario rules, review outcomes, logic checks). A model is optional and only helps structure free text and critique a preliminary conclusion in deep mode.

## Three operating modes

| Mode | How | Credentials | Status |
|---|---|---|---|
| A — Standalone | `OllamaGateway` (loopback 127.0.0.1) or `OpenAICompatibleGateway` (loopback by default, e.g. a local OmniRoute at `http://127.0.0.1:20128/v1`) | None for Ollama; an OpenAI-compatible key only if your endpoint requires one, read from `NEXUS_OPENAI_API_KEY` | Code paths unit-tested (URL rules, request shapes); **no live call was made** — neither Ollama nor OmniRoute was running on this machine (`--diagnostics ollama` returned unreachable) |
| B — JARVIS | JARVIS injects any object with `async complete(ModelRequest) -> ModelReply`; NEXUS uses JARVIS's keys and routing | None in NEXUS | Verified with ATLAS's own `MockGateway`/`ModelReply`/`RateLimited` classes; the JARVIS router adapter in [JARVIS integration](JARVIS_INTEGRATION.md) is **untested** |
| C — Mock | `MockGateway` replays fixtures or returns cautious, figure-free replies | None | VERIFIED in tests and evaluations |

Development-tool subscriptions (e.g. a Claude Code plan) do not provide runtime API access; NEXUS never assumes they do.

## Environment variables (standalone only)

See `.env.example`. None are read in JARVIS mode.

| Variable | Default | Use |
|---|---|---|
| `NEXUS_OLLAMA_MODEL` | — | Installed Ollama model name |
| `NEXUS_OLLAMA_PORT` | 11434 | Loopback port |
| `NEXUS_OPENAI_BASE_URL` | `http://127.0.0.1:20128/v1` | OpenAI-compatible endpoint; remote HTTPS needs `allow_remote=True` / `--allow-remote` |
| `NEXUS_OPENAI_MODEL` | `auto` | Model id |
| `NEXUS_OPENAI_API_KEY` | empty | Bearer key, only if the endpoint needs one |
| `NEXUS_REASONING_MODEL` | — | Documented for hosts; the CLI takes `--reasoning-model` |

## Gateway contract (identical to ATLAS/TITAN)

```python
@dataclass(frozen=True)
class ModelRequest: messages: list[dict]; schema: dict; max_tokens: int; model: str | None = None; tools: tuple[dict, ...] = ()
@dataclass
class ModelReply: content: str; input_tokens: int | None = None; output_tokens: int | None = None; tool_calls: list[dict] = []
```

Replies are read by attribute, so another specialist's `ModelReply` works. Structured output is accepted as JSON content or as a single function call named by NEXUS, and validated against the schema; one repair request is allowed in deep mode.

## Supported features

| Feature | How | Verified by |
|---|---|---|
| Structured output | JSON schema in `ModelRequest.schema` + function-call fallback | `test_gateway.test_structured_call_repair_and_function_calls` |
| Model selection | `ctx.model` by default; `ctx.reasoning_model` for deep mode only if the host grants `deep_reasoning` | `test_agent.test_deep_mode_uses_reasoning_model_only_when_granted` |
| Configurable depth | `context.depth` quick/standard/deep | integration tests |
| Context management | prompts capped at 24,000 chars; instruction-like text replaced before sending | `test_security.test_injection_is_scrubbed_before_model` |
| Tool calling | function tool advertised for structured replies | gateway tests |
| Streaming | `StreamingAdapter(gateway, on_chunk)` consumes `gateway.stream()` | `test_gateway.test_streaming_adapter` |
| Timeouts | `ctx.model_timeout` per call; `deadline_seconds` per task | gateway + agent tests |
| Cancellation | `ctx.cancel` event; checked before each tool | `test_agent.test_cancellation_and_deadline` |
| Usage accounting | `model_calls`, `input_tokens`, `output_tokens`, `usage_reported_calls` (+ `rate_limited`, `cache_hits` when they occur) | gateway tests |
| Rate limits | exceptions named `RateLimited` with `retry_after` are retried within `retry_limit` and the call budget | `test_gateway.test_retry_and_accounting`, ATLAS contract test |
| Bounded retries | `min(max_model_calls, retry_limit + 1)` attempts | same |
| Caching | `CachedGateway` LRU; cache hits are not counted as model calls | `test_gateway.test_cache_hits_are_not_model_calls` |

## Cost control

- Model use is **off by default**: it needs `context.use_model: true`, a gateway, the `model_use` grant, a non-zero budget and no `offline`/`no_model` constraint.
- Quick mode never calls a model. Standard mode makes at most one extraction call. Deep mode adds one critique call. Every call counts against `max_model_calls`; when the budget runs out NEXUS stops, returns its deterministic findings and marks the result `partial`.
- The stronger model is used only in deep mode and only with an explicit host grant. NEXUS never upgrades spending on its own.
- Remote endpoints need an explicit opt-in.
