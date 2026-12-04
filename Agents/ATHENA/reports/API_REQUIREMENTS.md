# Runtime and model access

Python 3.13.14 was used for development and verification. The package requires SymPy 1.14.x, jsonschema 4.x and defusedxml 0.x. PDF extraction uses the optional pypdf extra. SQLite with FTS5 ships with the tested Python installation. A built wheel and console entry point are available.

| Operating mode | Selection | Data path |
|---|---|---|
| Offline | Default | Local tools and lesson catalogue. |
| Standalone | `--provider ollama --model NAME` or `--provider compatible --model NAME` | An explicitly configured endpoint receives a schema-bound request when model assistance is needed. |
| Integrated | Pass a gateway to the async entry point | Host owns credentials, provider selection, cancellation and approvals. |
| Fixture | `--mock` | Replays a structured lesson selection locally. |

The gateway accepts `complete(ModelRequest) -> ModelReply`. Requests carry messages, JSON schema, optional tools, model identifier and maximum output tokens. Replies carry text, optional function-call arguments, and optional actual token counters. Zero reported tokens alongside zero usage-reported calls means the provider supplied no figures. Deep model selection needs the host's reasoning model and permission. The streaming adapter can consume chunks from an injected streaming gateway.

Standalone settings are listed in `.env.example`. Set them in the process environment. Remote compatible endpoints require HTTPS and explicit remote opt-in. Loopback Ollama and compatible endpoint probes did not find a service during verification. An API subscription or model download is unnecessary for local academic work.
