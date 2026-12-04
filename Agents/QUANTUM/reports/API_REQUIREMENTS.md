# API and model requirements

## No API key is required for core work

Ingestion, data quality, statistics, machine learning, forecasting, anomaly detection, visualization, experiment design, specialist evaluation, multi-agent analysis, routing analysis and failure analysis all run with `gateway=None`. This is verified by `tests/integration/test_scenarios.py::test_11_model_outage` and `tests/integration/test_agent.py::test_model_outage_keeps_deterministic_results`.

## Gateway contract (identical to ATLAS/TITAN/NEXUS)

```python
@dataclass(frozen=True)
class ModelRequest: messages: list[dict]; schema: dict; max_tokens: int; model: str | None = None; tools: tuple[dict, ...] = ()
@dataclass
class ModelReply:   content: str; input_tokens: int | None = None; output_tokens: int | None = None; tool_calls: list[dict] = []
class ModelGateway(Protocol):
    async def complete(self, request: ModelRequest) -> ModelReply: ...
```

Any object with `async complete()` works. An ATLAS `MockGateway`/`ModelReply` and an ATLAS-shaped adapter that raises `RateLimited` were run through QUANTUM in the contract tests (VERIFIED). A reply may also carry a `model` attribute (the provider-reported model identifier); benchmarks record it when present.

## Operating modes

| Mode | Implementation | Status |
|---|---|---|
| A — standalone | `OllamaGateway` (loopback only) or `OpenAICompatibleGateway` (loopback by default, such as a local OmniRoute; remote needs `allow_remote=True` and HTTPS). Configured by `QUANTUM_OLLAMA_*` / `QUANTUM_OPENAI_*` variables (see `.env.example`). | **Ollama: VERIFIED live** (qwen2.5:1.5b in `D:\Ollama`; diagnostics, benchmark, research explanation and objective parsing). OpenAI-compatible/OmniRoute: not live-tested (not installed here) |
| B — JARVIS | Host injects its gateway; no QUANTUM keys. Adapter in [JARVIS_INTEGRATION](JARVIS_INTEGRATION.md). | PARTIAL: written from `core.llm_router.chat`'s signature, not executed |
| C — mock | `MockGateway(reply=..., responder=...)` for fixtures and scripted benchmark subjects | VERIFIED |

## Model use per task

| Use | When | Calls | Data sent |
|---|---|---|---|
| Mode classification | deterministic routing found no mode, `model_use` granted | 1 (+1 repair) | scrubbed request text, list of modes |
| Objective parsing | train/forecast/statistics request without an identifiable column | 1 (+1 repair) | scrubbed request text, column **names and types** (instruction-like names masked). Never cell values |
| Research explanation | research mode | 1 (+1 repair) | scrubbed question, up to 4 curated notes |
| Benchmark execution | benchmark mode with `benchmark_execute` | items × models | the suite prompts only |

Everything is bounded by `request.max_model_calls` and `max_output_tokens`, a per-call timeout (`ctx.model_timeout`), and bounded retries on explicit rate limits only (`ctx.retry_limit`). Replies whose reported output exceeds the token limit are rejected. Cancellation is checked before each call, and a call that times out or is cancelled closes its connection immediately, so the provider stops generating (verified with a hung-server test).

Ollama note: its default context on this CPU-only machine is 4,096 tokens, and longer prompts are silently truncated. Pass `OllamaGateway(num_ctx=...)` for long prompts (the live comparison used 8,192 and checked Ollama's reported prompt sizes).

Capabilities: structured output (JSON content or a single function call, validated against the schema with one repair attempt); tool calling (passed through for benchmark items); streaming (`StreamingAdapter`); caching (`CachedGateway`, hits not counted as calls); reasoning depth (`reasoning_model` used only with the `deep_reasoning` grant). Multimodal input is NOT_IMPLEMENTED: QUANTUM has no image task.

## Costs

Paid execution happens only in benchmark mode, and only when all of the following hold: (1) the host declares a price for every model (`ExecutionContext.pricing`, 0 for local models), (2) the worst-case estimate (prompt characters / 3 plus `max_tokens` per item) is within `spending_limit_usd`, and (3) the call count fits `max_model_calls`. Recorded costs are labelled "provider tokens × host prices; not a bill". When a provider reports no usage, tokens are reported as unknown, not zero.
