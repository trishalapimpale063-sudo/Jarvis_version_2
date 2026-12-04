# API and runtime requirements

The validated runtime was CPython 3.12.14 on Windows. Package metadata accepts Python 3.11 or later. Core runtime dependencies are all from the standard library. Building from source needs setuptools. Installing the supplied wheel requires only a compatible Python environment and pip.

## Wire and host inputs

Use `await forge.execute_task(request, context, gateway)`. An `AgentResult` can be serialized with `result.to_dict()`. A host creates a trusted `forge.ExecutionContext` object. Passing a plain request dictionary as the host context is rejected.

| Input | Meaning |
| --- | --- |
| `request.allowed_tools` | Task-local tool names. Each must also appear in the host allowlist |
| `request.context.steps` | Up to eight objects with `tool` and optional `inputs`. All steps pass preflight before execution |
| `context.task_type` | Explicit engineering tool for natural-query routing in analyze mode |
| `context.log`, `context.cases`, `context.edit` | Diagnostic log, expected numeric examples or a proposed anchored edit |
| `context.use_model`, `context.model_path` | Request optional advice and optionally authorize selection of a short source excerpt, subject to host grants |
| `host.workspace`, `host.mode` | Trusted project root and one of analyze, propose, implement or verify |
| `host.approval`, `host.state_dir` | Exact patch/checkpoint ID and private external checkpoint directory |
| `host.isolated_runner`, `host.reviewed_snapshot` | Async callback receiving reviewed Python file bytes and their combined approved digest |
| `host.hash_budget_bytes` | Duplicate-file read allowance. Default 64 MiB, maximum 2 GiB per storage invocation |

The wire envelope accepts a positive deadline up to 3,600 seconds, 0â€“100 model calls and 0â€“65,536 output tokens. The parser rejects unknown envelope fields, invalid identifiers, non-finite JSON values and malformed inputs. The stdin interface accepts one request up to 100,000 bytes. Use `--list-tools` to inspect input and output shapes, permissions and effects.

## Model adapters

| Mode | Configuration | Evidence |
| --- | --- | --- |
| Deterministic | Omit the gateway | Offline evaluation and installed CLI |
| Mock | Pass `MockGateway` or use `--mock` | Deterministic replies, malformed replies, function-call handling and fixture usage accounting |
| Integrated | Inject an object implementing async `complete(ModelRequest)` | Actual ATLAS mock gateway used through the public FORGE entry point |
| Standalone | Set `FORGE_OPENAI_BASE_URL`, `FORGE_OPENAI_MODEL` and a key if required. Select `--provider openai` | Request/response mapping tested with a transport double. A live endpoint was unavailable |

`ModelRequest` carries messages, JSON schema, maximum tokens, optional model and a tuple of function descriptors. `ModelReply` carries content, optional input/output token counts and optional tool calls. A structured function reply can submit advice or one anchored edit. A model response cannot invoke execution tools. If the host enables streaming, an adapter may yield content deltas and final cumulative token counts through `stream(request)`. The built-in standalone transport uses non-streamed responses.

The HTTP adapter accepts loopback HTTP or explicitly authorized remote HTTPS. It disables inherited proxies and redirects. The key stays in process configuration. Token use is reported when the provider returns it. A rate refusal can be retried within the host retry limit and remaining task budget. Cancellation stops accepting responses. An HTTP call already in a worker thread can continue until its socket timeout. [Chat API reference](https://developers.openai.com/api/reference/resources/chat)

## Isolated tests

The optional Docker adapter needs a running local daemon and an already-installed Linux image containing Python, referenced by SHA-256 digest. The adapter sends a bounded JSON snapshot to the container over stdin. Neither a host mount nor network access is needed. This release has contract tests for the adapter boundary. A live container run remains unverified. [Docker run reference](https://docs.docker.com/engine/containers/run/)
