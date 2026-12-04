# API and dependency requirements

## Offline and integrated modes

Python 3.13 supplies SQLite, asyncio, graphlib, zoneinfo and the CLI. Windows requires `tzdata` for named zones. A machine with an IANA system database can use it directly. Optional `jsonschema` loads the installed peers’ nested validators during testing. There are no runtime dependencies on their source trees.

`await chronos.execute_task(request, context, gateway)` accepts JSON primitives or a peer request dataclass. The host supplies the context as a capability object. Request and host tool allowlists must both grant the chosen tool. Project reads additionally require `project_read`, a repository handle and a matching member of `project_ids`. Run `--list-tools` for mode names, input shapes, required result keys and permission declarations.

## Calendar availability

For calendar availability, grant `availability` on both tool lists and `calendar_read` on the trusted context. Inject a synchronous `calendar_reader.list_events(calendar_id, start, finish)` and scope its IDs with `calendar_ids`. Configure a transport deadline on any network-backed reader. The asynchronous agent offloads the read and returns free UTC intervals. The host owns calendar authentication. The request cannot supply its own reader or expand the permitted calendars.

## Model gateway

The peer-compatible interface is `async complete(ModelRequest) -> ModelReply`. A request contains messages, a JSON schema, a token ceiling, an optional model and tool definitions. The planning path requests a structured task array. It rejects returned tool calls. Integrated callers use their existing gateway, credentials and provider routing.

Select `use_model: true` in a planning request and grant `model_consult` on both allowlists plus host permission `model_use`. The host controls model selection, reasoning-depth guidance, model timeout, cancellation and retry limit. `stream_model=True` consumes a compatible injected async stream of text deltas. A running provider must cooperate with cancellation. Transport cancellation after an HTTP request leaves possible provider usage.

The request caps total calls and output tokens. A single decomposition allows at most 8,192 output tokens and retries only rate-limit responses, with at most two delayed retries inside the task deadline. Context includes the objective and constraints. Provider usage counters distinguish reported token consumption from unreported calls. The library has no billing estimator. Priority review, briefings, audits and recovery may also request a model selection of up to five evidence-linked observations. The host gets the original measured values and validated selections. Unknown observation indices are rejected.

## Standalone provider and diagnostics

Set `CHRONOS_OPENAI_BASE_URL`, `CHRONOS_OPENAI_MODEL` and, when needed, `CHRONOS_OPENAI_API_KEY` in the process environment. The CLI requires `--provider` to use that configuration. Remote HTTPS endpoints additionally require `--allow-remote`. Loopback HTTP is supported. The transport disables redirects and proxy inheritance.

`--diagnostics` works offline. With an explicitly selected provider it requests the model list. An incompatible endpoint or an invalid model plan yields a qualified result or diagnostic error. A live provider, subscription entitlement, quota and provider-specific support for JSON-schema responses must be established by the host. The tested HTTP endpoint was a synthetic loopback service.

