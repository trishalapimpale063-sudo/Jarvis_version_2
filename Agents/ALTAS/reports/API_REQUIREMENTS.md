# API and dependency requirements

## Runtime

Python 3.13.14 was used on Windows. The core depends on jsonschema 4.x. Tested optional components were httpx 0.29.0 for Ollama, openpyxl 3.1.5 and defusedxml 0.7.1 for XLSX, and pypdf 7.2.0 for PDF text. SQLite, CSV, subprocess management, decimal arithmetic and asyncio come from Python. Build metadata and accepted version ranges are in [pyproject.toml](../pyproject.toml). The package has no numerical ML runtime, embedding download or paid service requirement. [openpyxl project](https://pypi.org/project/openpyxl/) · [pypdf project](https://pypi.org/project/pypdf/)

## Request and response

Call `await atlas.execute_task(request, context, gateway)`. The request is a dict or TaskRequest dataclass. Supply protocol_version `1.0`, a bounded task_id, agent_id `atlas`, query and objective. Defaults are an empty context, constraints and tool allowlist, 60 seconds, five model submissions and 4,000 model output tokens. The request parser rejects unknown envelope fields, incompatible versions and invalid limits. The serialized request is bounded to 100,000 characters. The CLI accepts up to 100,000 input bytes.

| Setting | Accepted values |
|---|---|
| `context.steps` | One to twelve objects with exactly `tool` and `inputs` |
| `context.use_model` | Boolean requesting model-assisted evidence selection on educational tasks |
| `context.template_id` | Host-approved stored step template, used in place of explicit steps |
| `context.preference_id` | Host-approved brief or detailed summary preference |
| `constraints` | `offline`, `no_model`, `no_files`. Unsupported instructions need host translation |
| `allowed_tools` | List of tool names to intersect with host grants. An empty list grants no optional tool |
| `deadline_seconds` | Positive number up to 3,600 |
| `max_model_calls` | Integer from 0 to 100. The workflow makes one selection request with bounded rate-limit retries |
| `max_output_tokens` | Integer from 0 to 65,536, applied to model output. Zero disables generation |

AgentResult has protocol_version, task_id, agent_id, status, summary, findings, calculations, assumptions, sources, risks, limitations, verification, suggested_next_steps, requires_confirmation, usage and errors. Its `to_dict()` representation is JSON-serializable. Source IDs link findings and calculations to evidence in the same result. Source dates may be null for user-supplied values and file snapshots. Calculation inputs include the formula operands or a named and hashed source file and selected columns. `requires_confirmation` defaults to false because ATLAS exposes read-only analytical operations.

| Wire status | Meaning |
|---|---|
| completed | Requested supported operation ran and passed its applicable checks |
| partial | Usable evidence is incomplete, a check failed, a requested model failed, or data was unavailable |
| failed | Invalid envelope, incompatible protocol or unexpected execution failure |
| cancelled | Cancellation signal or task deadline |
| blocked | Missing authority or an excluded operation |
| needs_clarification | Missing, ambiguous or incompatible analytical inputs |

Usage records actual gateway submissions, tools invoked, elapsed milliseconds, observed input/output token totals and the number of calls reporting both token counts. A zero token subtotal with zero reporting calls means usage is unknown for submitted calls. Failed submissions still count. Tool discovery and health checks are local operations.

## Gateway

Implement `async complete(ModelRequest) -> ModelReply`. The request provides messages, JSON output schema, model selection, token limit and optional function definitions. ModelReply contains content, optional input/output token counts and optional tool calls. A streaming adapter can additionally implement `stream(request) -> AsyncIterator[ModelReply]`. The public task entry point returns one verified result after completion. Wire arbitrary providers through the host gateway. No OmniRoute-specific configuration is required in ATLAS.

Adapters should propagate asyncio cancellation and enforce transport timeouts. Raise `RateLimited(retry_after)` only for an explicit rate refusal. The host sets `model_timeout` and `retry_limit`. ATLAS clamps an individual retry delay to five seconds and counts retries against the request budget. Other provider failures return an error with any existing educational evidence. The adapter must enforce the generation limit at the provider and return measured usage when available.

Standalone Ollama uses an installed model, fixed IPv4 loopback, `POST /api/chat` for generation and `GET /api/tags` for readiness. It supports JSON schema responses, optional tools and asynchronous streaming. Defaults are port 11434 and a 15-second transport timeout. Set `ATLAS_OLLAMA_MODEL` and optionally `ATLAS_OLLAMA_PORT` in the process environment. [Ollama chat API](https://docs.ollama.com/api/chat)

## Research adapter

Supply an asynchronous callable `lookup(metric) -> list[dict]`, `approved_publishers={publisher: exact_hostname}`, today's date and an appropriate `max_age_days`. Each observation has metric, value, unit, observed_on, published_on, publisher, title and HTTPS url. Use ISO dates and a series ID that identifies geography, method, frequency and adjustment. Each task supports up to 40 observations per lookup.

The tool selects the newest eligible observation in the returned set, checks same-date agreement and freshness, and reports its date. With `compare_to`, it also requires a matching earlier observation and a consistent unit. The host's adapter must authenticate to its source, enforce licenses, filter approved datasets and interpret release calendars. ATLAS itself does not fetch arbitrary observation URLs.
